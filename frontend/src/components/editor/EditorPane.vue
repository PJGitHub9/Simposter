<script setup lang="ts">
import SiloCorners from '@/components/ui/SiloCorners.vue'
import { pickLogo } from '@/services/logoPick'
import PresetRefreshPrompt from '@/components/presets/PresetRefreshPrompt.vue'
import { candidateThumb, mediuxDisplayUrl } from '@/services/mediuxImage'
import { usePresetRefreshPrompt } from '@/composables/usePresetRefreshPrompt'
import { presetOverlayLists, type PresetOverlayLists } from '@/services/presetOverlayLists'
import { planDesign } from '@/services/planDesign'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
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
import AddToRetryQueueModal from '../AddToRetryQueueModal.vue'
import SendToServerModal from './SendToServerModal.vue'
import ImagePickerModal from './ImagePickerModal.vue'
import UploadPosterModal from './UploadPosterModal.vue'
import DesignerBar from './DesignerBar.vue'
import UiButton from '@/components/ui/UiButton.vue'
import ExternalLinksRow from './ExternalLinksRow.vue'
import PosterModeLine from './PosterModeLine.vue'
import MediuxFollowLine from './MediuxFollowLine.vue'
import MediuxFirstBanner from './MediuxFirstBanner.vue'
import { notifySendSummary } from '../../services/sendNotify'
import { getApiBase } from '../../services/apiBase'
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

const apiBase = getApiBase()

// A Jellyfin/Emby-sourced item (server_id !== 'plex-1', Quirk #65/#67) has no
// real Plex rating_key for /api/plex/send* to look up -- doSend()/
// doSendLogoOnly() branch on this to route through /api/media-server/send-*
// instead (Quirk #69), sending the already-rendered preview/selected logo
// URL directly rather than re-rendering server-side a second time (mirrors
// SquareArtModal.vue's established pattern). "Current Plex Poster/Logo"
// already works correctly for these items regardless (that endpoint was
// made server-aware back in Quirk #65) -- only the *label* is generic rather
// than Plex-specific here.
const isNonPlexItem = computed(() => !!props.movie.server_id && props.movie.server_id !== 'plex-1')
// Silo collections take a poster or backdrop but no logo (Quirk #240).
const siloCollection = computed(() => props.movie.mediaType === 'collection' && (props.movie.server_id || '').startsWith('silo-'))
const SILO_COLLECTION_MSG = "Silo collections take a poster or backdrop, not a logo."

// API mode (Poster API page / server-less search): a TMDb-identified item with no
// media-server item. `props.movie.key` is a synthetic `api-movie-<id>` then, so every
// rating_key-keyed request, cache write and server send/save below is skipped.
const isApiMode = computed(() => !!props.movie?.apiMode)

// ── Multi-server preview + send (movies/collections only for now — see
// CLAUDE.md's Phase 4b editor-parity Quirk) ─────────────────────────────────
// A merged item (Quirk #65/#67) collapses to ONE card, but `other_servers`
// (backend/database.py's _dedupe_by_tmdb_id()) carries the {server_id,
// rating_key} of every OTHER linked server the same title was also found on
// -- this is the full list of servers this editor session can preview/send
// against, the loaded item's own server always first.
type LinkedServer = { server_id: string; rating_key: string }
const linkedServers = computed<LinkedServer[]>(() => {
  const current: LinkedServer = { server_id: props.movie.server_id || 'plex-1', rating_key: props.movie.key }
  const others = (props.movie.other_servers || []).map(s => ({ server_id: s.server_id, rating_key: s.rating_key }))
  return [current, ...others]
})
const hasMultipleServers = computed(() => linkedServers.value.length > 1)

// Prefers a user-supplied name ("jellyfin-main") over the generic type label
// ("Jellyfin") -- see mediaServerLabel.ts's own docstring for why this is
// shared rather than reimplemented per file.
function serverTypeLabel(serverId: string): string {
  return mediaServerLabel(serverId, settings.mediaServers.value)
}

// Which server's "Current Poster/Logo" is being previewed right now --
// independent of `isNonPlexItem` (which still describes the loaded item's
// OWN home server, used for preset/render logic elsewhere) and independent
// of `sendTargetIds` below (previewing one server doesn't have to mean
// you're about to send to only that one).
const viewingServerId = ref(props.movie.server_id || 'plex-1')
watch(() => props.movie.key, () => { viewingServerId.value = props.movie.server_id || 'plex-1' })
const viewingRatingKey = computed(() =>
  linkedServers.value.find(s => s.server_id === viewingServerId.value)?.rating_key || props.movie.key
)
function cycleViewingServer(direction: 1 | -1) {
  const ids = linkedServers.value.map(s => s.server_id)
  const idx = ids.indexOf(viewingServerId.value)
  viewingServerId.value = ids[(idx + direction + ids.length) % ids.length]!
}

const currentPosterLabel = computed(() => `Current Poster (${serverTypeLabel(viewingServerId.value)})`)
const currentLogoLabel = computed(() => `Current Logo (${serverTypeLabel(viewingServerId.value)})`)

// Which server(s) "Send"/"Send Logo" actually target -- a real multi-select
// set (not just "one server or all"), driven by SendToServerModal.vue.
// Replaces the old inline dropdown + separate checkbox/button row, which
// user-reported directly as cluttered. Defaults to every currently-known
// linked server, matching this editor's pre-multi-server behavior exactly
// for any non-linked item (hasMultipleServers is false there, so the modal
// never opens and this is never read as anything but that one server).
const sendTargetIds = ref<Set<string>>(new Set())
watch(linkedServers, (servers) => {
  const validIds = new Set(servers.map(s => s.server_id))
  const stillValid = Array.from(sendTargetIds.value).filter(id => validIds.has(id))
  sendTargetIds.value = stillValid.length > 0 ? new Set(stillValid) : validIds
}, { immediate: true })
const showSendModal = ref(false)
const sendModalOptions = computed(() => linkedServers.value.map(s => ({ server_id: s.server_id, label: serverTypeLabel(s.server_id) })))
const sendButtonLabel = computed(() => {
  if (!hasMultipleServers.value) return isNonPlexItem.value ? 'Send Poster' : 'Send to Plex'
  return 'Send to Media Server'
})

// ── Overlay only titles ─────────────────────────────────────────────────────
// For an Overlay only title the manual settings don't apply: the poster is the
// server's current one and only the preset's overlays are drawn on it.
const posterMode = ref('full')
type MediuxFirstInfo = {
  status: string; creator?: string; rank?: number; set_title?: string; image_data?: string; reason?: string
  preset_name?: string; overlays?: boolean; kept_by_hand?: boolean; pending?: boolean
  overlay_preset?: { template_id: string; preset_id: string; preset_name: string; source: string; source_text?: string } | null
}
const overlayOnly = computed(() => posterMode.value === 'overlay_only' && !isApiMode.value && props.movie.mediaType !== 'collection')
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
function overlayOnlyBody(extra: Record<string, unknown> = {}) {
  return {
    server_id: props.movie.server_id || 'plex-1',
    rating_key: props.movie.key,
    is_tv: false,
    library_id: props.movie.library_id != null ? String(props.movie.library_id) : null,
    template_id: selectedTemplate.value,
    preset_id: selectedPreset.value,
    overlay_config_ids: [...options.value.overlayConfigIds],
    overlay_config_ids_below: [...options.value.overlayConfigIdsBelow],
    ...extra,
  }
}
// The preview is drawn on the poster of the server picked with ‹ › in the
// Current column, so it shows what that server will get.
function overlayOnlyViewing() {
  const hit = linkedServers.value.find(s => s.server_id === viewingServerId.value)
  return hit
    ? { server_id: hit.server_id, rating_key: hit.rating_key }
    : { server_id: props.movie.server_id || 'plex-1', rating_key: props.movie.key }
}
async function doOverlayOnlyPreview(refreshBase = false) {
  const seq = ++overlayOnlySeq
  const key = props.movie.key
  overlayOnlyMessage.value = ''
  render.loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-only/preview`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(overlayOnlyBody({ ...overlayOnlyViewing(), refresh_base: refreshBase })),
    })
    const data = await res.json().catch(() => ({}))
    if (seq !== overlayOnlySeq || key !== props.movie.key) return
    if (data.status === 'ok' && data.image_data) {
      previewRequestSeq++ // a design render still in flight must not overwrite this
      render.lastPreview.value = data.image_data
      overlayOnlyHasOverlays.value = !!data.has_overlays
      overlayOnlyOverlaidBase.value = !!data.overlaid_base
      overlayOnlyTarget.value = { ...overlayOnlyViewing(), season_index: null }
      lastPreviewKey.value = key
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
async function doOverlayOnlySend() {
  const targets = resolveSendTargets()
  posterSending.value = true
  try {
    const res = await fetch(`${apiBase}/api/overlay-only/send`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(overlayOnlyBody({ targets: targets.map(t => ({ server_id: t.server_id, rating_key: t.rating_key })) })),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || 'Failed to send')
    if (!data.sent) throw new Error(data.results?.[0]?.reason || 'Failed to send')
    success(data.sent === data.total ? 'Overlays applied and sent!' : `Sent to ${data.sent}/${data.total} server(s)`)
    followRefresh.value += 1
    await new Promise(resolve => setTimeout(resolve, 600))
    await fetchExistingPoster()
  } catch (err: unknown) {
    notifyError(err instanceof Error ? err.message : 'Failed to send')
  } finally {
    posterSending.value = false
  }
}
watch([overlayOnly, () => props.movie.key, viewingServerId], ([on]) => { if (on) doOverlayOnlyPreview() })

// ── MediUX first titles (v1.9.33) ──────────────────────────────────────────
// The preview shows the poster MediUX first sends (the best-ranked creator's,
// with the design preset's overlays in the overlays variant). "Preview
// my own render" switches back to the normal editor render, which Send sends.
const mediuxFirst = computed(() => (posterMode.value === 'mediux' || posterMode.value === 'mediux_overlay')
  && !isApiMode.value && props.movie.mediaType !== 'collection')
const mxOwn = ref(false)
const mxInfo = ref<MediuxFirstInfo | null>(null)
const mxBusy = ref(false)
const mxApplying = ref(false)
let mxSeq = 0
const mxShowing = computed(() => mediuxFirst.value && !mxOwn.value && mxInfo.value?.status === 'mediux')
async function doMediuxFirstPreview(): Promise<string> {
  const seq = ++mxSeq
  const key = props.movie.key
  mxBusy.value = true
  render.loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/mediux-first/preview`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        server_id: props.movie.server_id || 'plex-1', library_id: props.movie.library_id != null ? String(props.movie.library_id) : '',
        media_type: 'movie', tmdb_id: props.movie.tmdb_id || null, rating_key: String(props.movie.key), mode: posterMode.value,
      }),
    })
    const data: MediuxFirstInfo = await res.json().catch(() => ({ status: 'error', reason: 'Could not read the answer.' }))
    if (seq !== mxSeq || key !== props.movie.key) return 'stale'
    mxInfo.value = data
    if (data.status === 'mediux' && data.image_data) {
      previewRequestSeq++ // a design render still in flight must not overwrite this
      render.lastPreview.value = data.image_data
      lastPreviewKey.value = key
      previewDirty.value = false
    }
    return data.status
  } catch {
    if (seq === mxSeq) mxInfo.value = { status: 'error', reason: 'Could not reach Simposter.' }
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
      body: JSON.stringify({ ...{ server_id: props.movie.server_id || 'plex-1', library_id: props.movie.library_id != null ? String(props.movie.library_id) : '', media_type: 'movie', tmdb_id: props.movie.tmdb_id || null }, template_id: selectedTemplate.value, preset_id: selectedPreset.value }),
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
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ server_id: props.movie.server_id || 'plex-1', library_id: props.movie.library_id != null ? String(props.movie.library_id) : '',
        media_type: 'movie', tmdb_id: props.movie.tmdb_id || null }),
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
watch([mediuxFirst, posterMode, () => props.movie.key], ([on], old) => {
  mxInfo.value = null
  if (old && old[2] !== props.movie.key) mxOwn.value = false
  if (on && !mxOwn.value) { render.lastPreview.value = ''; doPreview() }
  else if (!on && old && old[0]) { mxOwn.value = false; render.lastPreview.value = ''; doPreview() }
})
function refreshCurrentPoster() {
  fetchExistingPoster(true)
  if (overlayOnly.value) doOverlayOnlyPreview(true)
}

const tmdbId = ref<number | null>(null)
const posters = ref<{ url: string; thumb?: string; has_text?: boolean; language?: string; source?: string; mediux_creator?: string; mediux_set_id?: string }[]>([])
// Backdrops offered as poster backgrounds. Editor-only: which list is shown, and the
// per-background zoom/pan below, are never saved into a preset.
const backdrops = ref<{ url: string; thumb?: string; has_text?: boolean; language?: string; source?: string; mediux_creator?: string }[]>([])
const candidateKind = ref<'posters' | 'backdrops'>('posters')
const showImagePicker = ref(false)
// Separate from posterFilter on purpose: posterFilter is a preset field that Batch Edit
// uses to auto-pick posters; the backdrop filter is editor-only.
const backdropFilter = ref<'all' | 'textless' | 'text'>('all')
const matchesTextFilter = (p: { has_text?: boolean; language?: string }, f: 'all' | 'textless' | 'text') =>
  f === 'textless' ? p.has_text === false || !p.language : f === 'text' ? p.has_text === true : true
const logos = ref<{ url: string; thumb?: string; color?: string; language?: string; source?: string; type?: string }[]>([])
const labels = ref<string[]>([])
const selectedLabels = ref<Set<string>>(new Set())
const existingPoster = ref<string | null>(null)
const existingLogo = ref<string | null>(null)
const logoRefreshKey = ref(0)

const posterFilter = ref<'all' | 'textless' | 'text'>('all')
const posterLanguageFilter = ref<'all' | 'en' | 'with_lang'>('all')
const showTmdbPosters = ref(true)
const showFanartPosters = ref(true)
const showMediuxPosters = ref(true)
const logoPreference = ref<'first' | 'white' | 'color'>('first')
const logoLanguageFilter = ref<'all' | 'en' | 'with_lang'>('all')
const showTmdbLogos = ref(true)
const showFanartLogos = ref(true)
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
// The picked poster when it came from a MediUX set: the editor offers to
// send that set and follow it (MediuxFollowLine).
const pickedMediuxPoster = computed(() =>
  posters.value.find(p => p.url === selectedPoster.value && p.source === 'mediux' && p.mediux_set_id) || null)
const selectedLogo = ref<string | null>(null)
const POSTER_CACHE_KEY = 'simposter-poster-cache'

// Collections have no logo source of their own (TMDb collections carry
// posters/backdrops only) — this lets the user borrow a logo from one of the
// collection's member movies instead (works for a franchise's shared logo,
// not for studio/curated collections with no single representative movie).
const collectionMovies = ref<{ key: string; title: string; year?: number | null; media_type?: 'movie' | 'tv' }[]>([])
// A collection in a TV library holds shows: no TMDb collection exists for it, so
// posters, backdrops and logos come from the member shows instead.
const isTvCollection = computed(() => props.movie.mediaType === 'collection' && props.movie.collectionOf === 'tv')
const selectedCollectionMovieKey = ref<string | null>(null)
const loadingCollectionLogo = ref(false)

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
    console.error('[EditorPane] Poster upload failed:', e)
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
  uploadedPosterUrl.value = null
  if (selectedPoster.value && selectedPoster.value === uploadedPosterUrl.value) {
    selectedPoster.value = posters.value[0]?.url || null
  }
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
    selectedLogo.value = uploadedLogoUrl.value
  } catch (e) {
    console.error('[EditorPane] Logo upload failed:', e)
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
  uploadedLogoUrl.value = null
  if (selectedLogo.value && selectedLogo.value === uploadedLogoUrl.value) {
    selectedLogo.value = filteredLogos.value[0]?.url || null
  }
}

// Upload-choice modal (local file or remote URL) for both poster and logo —
// replaces clicking the drop zone opening a native file dialog directly.
// Dragging a file straight onto the zone still uploads immediately via
// uploadPosterFile()/uploadLogoFile() above, unaffected by this.
const showPosterUploadModal = ref(false)
const showLogoUploadModal = ref(false)
const onPosterUploaded = (url: string) => {
  uploadedPosterUrl.value = url
  selectedPoster.value = url
  showPosterUploadModal.value = false
}
const onLogoUploaded = (url: string) => {
  uploadedLogoUrl.value = url
  selectedLogo.value = url
  showLogoUploadModal.value = false
}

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
  overlayConfigIdsBelow: [] as string[]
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
// Which item the current lastPreview was rendered for -- lastPreview survives a
// switch to another item until that item's first render lands, so Pin checks this.
const lastPreviewKey = ref<string | null>(null)

// Monotonic counter guarding against out-of-order preview responses: dragging a
// slider can fire several overlapping preview requests for the same movie (network/
// render time varies), and without this an older, slower response landing after a
// newer one would stomp the current preview with stale slider values.
let previewRequestSeq = 0

const { success, error: notifyError, info: notifyInfo } = useNotification()

const presetService = usePresetService()
// v1.9.161: a Simposter-type collection offers its own collection presets first.
presetService.collectionMode.value = props.movie.mediaType === 'collection'
watch(() => props.movie.mediaType, t => { presetService.collectionMode.value = t === 'collection' })
const collectionPresetList = computed(() => presets.value.filter(p => p.template_id === 'collection'))
const posterPresetListForCollection = computed(() => presets.value.filter(p => p.template_id !== 'collection'))
const templates = presetService.templates
const presets = presetService.presets
const selectedTemplate = presetService.selectedTemplate
const selectedPreset = presetService.selectedPreset
const presetLoading = presetService.loading
const newPresetId = ref('')

// Collection presets (v1.9.161) are drawn the same way as poster presets.
const isUniformLogo = computed(() => selectedTemplate.value === 'uniformlogo' || selectedTemplate.value === 'collection')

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
      logoPreference: logoPreference.value,
      logoLanguageFilter: logoLanguageFilter.value,
      showTmdbLogos: showTmdbLogos.value,
      showFanartLogos: showFanartLogos.value,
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
  const d = await planDesign(props.movie, false)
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
    if (typeof state.showMediuxPosters === 'boolean') showMediuxPosters.value = state.showMediuxPosters
    if (state.logoPreference) logoPreference.value = state.logoPreference
    // Only restore language filters if they're not set to default 'all' (prefer global settings)
    if (state.logoLanguageFilter && state.logoLanguageFilter !== 'all') logoLanguageFilter.value = state.logoLanguageFilter
    if (typeof state.showTmdbLogos === 'boolean') showTmdbLogos.value = state.showTmdbLogos
    if (typeof state.showFanartLogos === 'boolean') showFanartLogos.value = state.showFanartLogos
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
const imageSourceCounts = computed(() => countBySource(candidateKind.value === 'backdrops' ? backdrops.value : posters.value))
const logoSourceCounts = computed(() => countBySource(logos.value))

const filteredPosters = computed(() => {
  if (candidateKind.value === 'backdrops') {
    return backdrops.value.filter((p) => {
      if (!matchesTextFilter(p, backdropFilter.value)) return false
      const src = (p.source || 'tmdb').toLowerCase()
      if (src === 'mediux') return showMediuxPosters.value
      if (src === 'fanart') return showFanartPosters.value
      return showTmdbPosters.value
    })
  }
  let items = posters.value
  if (onServerPoster.value) return items
  if (posterFilter.value === 'textless') {
    items = items.filter((p) => p.source !== 'mediux' && (p.has_text === false || !p.language))
  } else if (posterFilter.value === 'text') {
    items = items.filter((p) => p.has_text === true)
  }

  // Skip language filter when showing textless posters
  if (posterFilter.value !== 'textless') {
    if (posterLanguageFilter.value === 'en') {
      items = items.filter((p) => (p.language || '').toLowerCase() === 'en' || (p.language || '').toLowerCase() === 'eng')
    } else if (posterLanguageFilter.value === 'with_lang') {
      items = items.filter((p) => !!p.language)
    }
  }

  items = items.filter((p) => {
    const src = (p.source || 'tmdb').toLowerCase()
    if (src === 'mediux') return showMediuxPosters.value
    if (src === 'fanart') return showFanartPosters.value
    return showTmdbPosters.value
  })

  return items
})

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
  if (logoLanguageFilter.value === 'en') {
    items = items.filter((l) => (l.language || '').toLowerCase() === 'en' || (l.language || '').toLowerCase() === 'eng' || !l.language)
  } else if (logoLanguageFilter.value === 'with_lang') {
    items = items.filter((l) => !!l.language)
  }
  if (!showClearArt.value) {
    items = items.filter((l) => (l.type || 'logo') === 'logo')
  }
  items = items.filter((l) => {
    const src = (l.source || 'tmdb').toLowerCase()
    if (src === 'fanart') return showFanartLogos.value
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

const optionsPayload = computed(() => ({
  // bgZoom/bgShiftX are editor-only adjustments for the chosen background (not preset fields)
  poster_zoom: (options.value.posterZoom / 100) * (bgZoom.value / 100),
  poster_shift_y: options.value.posterShiftY / 100,
  poster_shift_x: bgShiftX.value / 100,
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
}))

const bgUrl = computed(() => selectedPoster.value || '')

// Zoom (%) and horizontal pan (%) for the current background, remembered per image so
// switching between candidates keeps each one's framing. Editor-only: sent with
// preview/save/send, never written to a preset.
const bgAdjust = ref<Record<string, { zoom: number; shiftX: number }>>({})
// Zoom/pan are only offered (and only applied) when the background is a backdrop.
const isBackdropBg = computed(() => !!bgUrl.value && backdrops.value.some((b) => b.url === bgUrl.value))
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
const logoUrl = computed(() => (logoMode.value === 'none' ? '' : selectedLogo.value || ''))

const reloadPreset = async () => {
  await presetService.load()
  const p = presets.value.find((x) => x.id === selectedPreset.value)
  if (p?.options) {
    const o = p.options
    // Reset text overlay defaults first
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
    // Always from the new preset (none = none), and copies, so ticking a box
    // doesn't edit the loaded preset's own list.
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

    // Load text overlay settings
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

  const beforeOverlays = storedOverlayLists()
  await presetService.savePreset(backendOptions)
  if (!presetService.error.value) {
    success('Design saved!')
    await offerPresetRefresh(beforeOverlays)
  } else {
    notifyError(`Failed to save: ${presetService.error.value}`)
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

  await presetService.savePresetAs(slugified, backendOptions)
  if (!presetService.error.value) {
    selectedPreset.value = slugified
    success('Design saved as new!')
    newPresetId.value = ''
  } else {
    notifyError(`Failed to save: ${presetService.error.value}`)
  }
}

const applyLogoPreference = () => {
  if (!logos.value.length) return
  if (logoMode.value === 'none') return
  const ordered = filteredLogos.value
  if (!ordered.length) return
  const shown = ordered[0]?.url || null
  selectedLogo.value = shown
  void matchBatchLogo(shown)
}

// v2.2.0-beta.12: the order above guesses which logos are white from their
// file names. Ask for the pick Batch Edit and webhooks make (it
// looks at the logos), so the editor starts on the same one. A logo picked
// here meanwhile, another title or a filtered-out logo keeps what is shown.
let logoPickSeq = 0
const matchBatchLogo = async (shown: string | null) => {
  const seq = ++logoPickSeq
  const id = tmdbId.value
  if (!id) return
  const url = await pickLogo(id, (props.movie.mediaType || 'movie') === 'tv-show', { logo_preference: logoPreference.value, logo_mode: logoMode.value },
    { template_id: selectedTemplate.value, preset_id: selectedPreset.value })
  if (seq !== logoPickSeq || id !== tmdbId.value || selectedLogo.value !== shown || url === undefined) return
  if (url === null || filteredLogos.value.some((l) => l.url === url)) selectedLogo.value = url
}
const chooseLogo = (url: string | null) => {
  logoPickSeq++
  selectedLogo.value = url
}

const applyPosterFilter = () => {
  if (!posters.value.length) return
  if (posterFilter.value === 'textless') {
    const textless = posters.value.find((p) => p.has_text === false)
    if (textless) selectedPoster.value = textless.url
    else if (!selectedPoster.value) selectedPoster.value = posters.value[0]?.url || null
  } else if (posterFilter.value === 'text') {
    const withText = posters.value.find((p) => p.has_text === true)
    if (withText) selectedPoster.value = withText.url
    else if (!selectedPoster.value) selectedPoster.value = posters.value[0]?.url || null
  } else if (!selectedPoster.value && posters.value.length) {
    const firstPoster = posters.value[0]
    if (firstPoster) selectedPoster.value = firstPoster.url
  }
}

// A movie with no TMDb art (or no key) is drawn on the poster its server has, as a show is.
const onServerPoster = ref(false)
const noArtText = computed(() => posters.value.length ? 'No poster matches the filter. Show all posters, or upload one.' : 'No poster art found. Upload one, or paste a link.')
const fetchTmdbAssets = async () => {
  onServerPoster.value = false
  const key = props.movie.key
  await loadTmdbAssets()
  if (key !== props.movie.key || posters.value.length || isApiMode.value || (props.movie.mediaType || 'movie') !== 'movie') return
  const res = await fetch(`${apiBase}/api/movie/${key}/poster?meta=1`).then(r => r.ok ? r.json() : null).catch(() => null)
  if (key !== props.movie.key || !res?.url || posters.value.length) return
  const url = `${apiBase}/api/movie/${key}/poster`
  posters.value = [{ url, thumb: url, source: 'server' }]
  onServerPoster.value = true
  selectedPoster.value = url
}
const loadTmdbAssets = async () => {
  posters.value = []
  backdrops.value = []
  bgAdjust.value = {}
  logos.value = []
  selectedPoster.value = null
  selectedLogo.value = null
  try {
    const mediaType = props.movie.mediaType || 'movie'

    if (mediaType === 'collection') {
      // Plex collections carry no TMDb ID of their own — resolved via a
      // one-time title search, cached server-side (collection_cache.tmdb_collection_id).
      // TMDb collections have posters/backdrops but no logos (unlike movies/shows) —
      // Fanart.tv does have franchise-wide logos, tagged under the same TMDb
      // collection ID in its /v3/movies/{id} namespace (verified live against
      // the LOTR collection). Falls back to an empty list if Fanart has none
      // for this collection; the "Import Logo From Movie" picker still covers that case.
      if (isTvCollection.value) {
        // TV collection: load the member shows and start from the first one.
        tmdbId.value = null
        await fetchCollectionMovies()
        const first = collectionMovies.value[0]
        if (first) {
          selectedCollectionMovieKey.value = first.key
          await importLogoFromMovie(first.key)
        }
        return
      }
      fetchCollectionMovies()

      const tmdbRes = await fetch(`${apiBase}/api/collection/${props.movie.key}/tmdb`)
      const tmdb = await tmdbRes.json()
      tmdbId.value = tmdb.tmdb_id || null
      if (!tmdbId.value) return

      const [imgRes, fanartRes] = await Promise.all([
        fetch(`${apiBase}/api/tmdb/collection/${tmdbId.value}/images`),
        fetch(`${apiBase}/api/tmdb/collection/${tmdbId.value}/fanart-logos`)
      ])
      const imgs = await imgRes.json()
      const fanart = await fanartRes.json()
      posters.value = imgs.posters || []
      backdrops.value = imgs.backdrops || []
      logos.value = fanart.logos || []
      applyPosterFilter()
      applyLogoPreference()
      return
    }

    const isTvShow = mediaType === 'tv-show'

    if (isApiMode.value) {
      // No media-server item: the TMDb id comes with the item itself.
      tmdbId.value = Number(props.movie.tmdb_id) || null
    } else {
      // Use appropriate endpoint for TMDB ID lookup
      const tmdbEndpoint = isTvShow
        ? `${apiBase}/api/tv-show/${props.movie.key}/tmdb`
        : `${apiBase}/api/movie/${props.movie.key}/tmdb`

      const tmdbRes = await fetch(tmdbEndpoint)
      const tmdb = await tmdbRes.json()
      tmdbId.value = tmdb.tmdb_id || null
    }
    if (!tmdbId.value) return

    // Use appropriate endpoint for images
    const imagesEndpoint = isTvShow
      ? `${apiBase}/api/tmdb/tv/${tmdbId.value}/images`
      : `${apiBase}/api/tmdb/${tmdbId.value}/images`

    const imgRes = await fetch(imagesEndpoint)
    const imgs = await imgRes.json()
    posters.value = imgs.posters || []
    backdrops.value = imgs.backdrops || []
    logos.value = imgs.logos || []
    applyPosterFilter()
    applyLogoPreference()
  } catch (e) {
    console.error(e)
  }
}

const fetchCollectionMovies = async () => {
  collectionMovies.value = []
  selectedCollectionMovieKey.value = null
  try {
    const res = await fetch(`${apiBase}/api/collection/${props.movie.key}/movies`)
    if (!res.ok) return
    const data = await res.json()
    collectionMovies.value = data.movies || []
  } catch (e) {
    console.error(e)
  }
}

const importLogoFromMovie = async (movieKey: string | null) => {
  if (!movieKey) return
  loadingCollectionLogo.value = true
  try {
    const member = collectionMovies.value.find(m => m.key === movieKey)
    const memberIsTv = member?.media_type === 'tv'
    const tmdbRes = await fetch(`${apiBase}/api/${memberIsTv ? 'tv-show' : 'movie'}/${movieKey}/tmdb`)
    const tmdb = await tmdbRes.json()
    const movieTmdbId = tmdb.tmdb_id || null
    if (!movieTmdbId) {
      logos.value = []
      return
    }
    const imgRes = await fetch(`${apiBase}/api/tmdb/${memberIsTv ? 'tv/' : ''}${movieTmdbId}/images`)
    const imgs = await imgRes.json()
    logos.value = imgs.logos || []
    if (isTvCollection.value) {
      // No collection of its own to take posters from: use the member's.
      posters.value = imgs.posters || []
      backdrops.value = imgs.backdrops || []
      applyPosterFilter()
    }
    applyLogoPreference()
  } catch (e) {
    console.error(e)
  } finally {
    loadingCollectionLogo.value = false
  }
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
    // This item's library (all movie libraries when unknown), plus "Overlay"
    // while Kometa compatibility is on.
    const defaultToRemove = labelsToRemoveFor(props.movie.library_id, 'movie')

    selectedLabels.value = new Set(defaultToRemove.filter((label: string) => labels.value.includes(label)))
  } catch (e) {
    console.error(e)
  }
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
    const refreshFlag = typeof forceRefresh === 'boolean'
      ? forceRefresh
      : false
    const ratingKey = viewingRatingKey.value
    // Only the item's OWN home server's fetch updates the shared cross-component
    // poster cache (used by the grid thumbnail elsewhere, useMovies.ts) --
    // previewing a linked server's poster must never overwrite what the grid
    // shows for this item's own primary card.
    const isOwnServer = viewingServerId.value === (props.movie.server_id || 'plex-1')
    const mediaType = props.movie.mediaType || 'movie'
    const isTvShow = mediaType === 'tv-show'
    const endpoint = isTvShow
      ? `${apiBase}/api/tv-show/${ratingKey}/poster?meta=1${refreshFlag ? '&force_refresh=1' : ''}`
      : `${apiBase}/api/movie/${ratingKey}/poster?meta=1${refreshFlag ? '&force_refresh=1' : ''}`

    const res = await fetch(endpoint)
    if (!res.ok) {
      existingPoster.value = null
      if (isOwnServer) updateGlobalPosterCache(props.movie.key, null)
      return
    }
    const data = await res.json()
    if (data.url) {
      // Use absolute URL so it works when API is on another host/port
      existingPoster.value = data.url.startsWith('http')
        ? data.url
        : `${apiBase}${data.url}`
      if (isOwnServer) updateGlobalPosterCache(props.movie.key, existingPoster.value)
    } else {
      existingPoster.value = null
      if (isOwnServer) updateGlobalPosterCache(props.movie.key, null)
    }
    // Force re-render by toggling key
    posterRefreshKey.value += 1
  } catch (err) {
    console.error('Failed to fetch existing poster:', err)
    existingPoster.value = null
    if (viewingServerId.value === (props.movie.server_id || 'plex-1')) updateGlobalPosterCache(props.movie.key, null)
  }
}

// After a send: refresh the grid thumbnail of every other server's copy that
// got the poster. fetchExistingPoster() only refreshes the one on screen.
const refreshSentThumbnails = async (sent: { server_id: string; rating_key: string }[]) => {
  if (isApiMode.value) return
  const kind = (props.movie.mediaType || 'movie') === 'tv-show' ? 'tv-show' : 'movie'
  await Promise.all(sent.filter(t => t.rating_key && t.rating_key !== viewingRatingKey.value).map(async (t) => {
    try {
      const res = await fetch(`${apiBase}/api/${kind}/${t.rating_key}/poster?meta=1`)
      if (!res.ok) return
      const data = await res.json()
      if (data.url) updateGlobalPosterCache(t.rating_key, data.url.startsWith('http') ? data.url : `${apiBase}${data.url}`)
    } catch { /* the grid catches up on its next load */ }
  }))
}

const fetchExistingLogo = async (forceRefresh = false) => {
  if (isApiMode.value) { existingLogo.value = null; return }
  try {
    const ratingKey = viewingRatingKey.value
    const params = `${forceRefresh ? 'force_refresh=1&' : ''}v=${Date.now()}`
    const url = `${apiBase}/api/logo/${ratingKey}?${params}`
    const res = await fetch(url)
    existingLogo.value = res.ok ? url : null
    logoRefreshKey.value += 1
  } catch {
    existingLogo.value = null
  }
}

// Switching which linked server's poster/logo is being previewed re-fetches
// both against that server's own rating_key.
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

const doPreview = async () => {
  if (overlayOnly.value) return doOverlayOnlyPreview()
  if (mediuxFirst.value && !mxOwn.value) {
    // Same title and mode: the MediUX poster doesn't change with the editor's settings.
    if (mxInfo.value?.status === 'mediux' && lastPreviewKey.value === props.movie.key && render.lastPreview.value) { previewDirty.value = false; return }
    const st = mxInfo.value && mxInfo.value.status !== 'mediux' ? mxInfo.value.status : await doMediuxFirstPreview()
    if (st === 'mediux' || st === 'stale') return
    // No ranked creator has it (or MediUX can't be read): the editor's own render below.
  }
  if (!bgUrl.value) return
  // Capture the target item's identity and this request's sequence number before
  // it goes out. If the user switches to a different movie/collection, or fires
  // another preview (e.g. dragging a slider) while this one is still in flight, a
  // slower earlier request resolving later must not overwrite the preview of
  // whatever is now current (skipLastPreviewUpdate=true — see the identical
  // pattern in TvShowEditorPane.vue's doPreview() for the season-switching case).
  const capturedMovieKey = props.movie.key
  const requestSeq = ++previewRequestSeq
  const capturedChangeSeq = previewChangeSeq
  const result = await render.preview(props.movie, bgUrl.value, logoUrl.value, optionsPayload.value, selectedTemplate.value, selectedPreset.value, false, true)
  if (result?.image_base64 && props.movie.key === capturedMovieKey && requestSeq === previewRequestSeq) {
    render.lastPreview.value = `data:image/jpeg;base64,${result.image_base64}`
    lastPreviewKey.value = capturedMovieKey
    if (previewChangeSeq === capturedChangeSeq) previewDirty.value = false
  }
}

const doSave = async () => {
  if (isApiMode.value) return
  if (!bgUrl.value) {
    notifyError('No image is picked. Pick one under Image, or enter an image address.')
    return
  }
  // v2.2.0-beta.12: with the title's library, so {library} in the save path is
  // its name and not "default".
  const libraryId = props.movie.library_id != null ? String(props.movie.library_id) : null
  const res = await render.save(props.movie, bgUrl.value, logoUrl.value, optionsPayload.value, selectedTemplate.value, selectedPreset.value, libraryId)
  if (!res) {
    notifyError(render.error.value || 'Save failed')
  } else if (typeof res.saved_path === 'string') {
    success(`Saved to ${res.saved_path}`)
  } else {
    success('Saved to disk')
  }
}

const sendLogo = ref((settings.plex.value as any).sendLogosToPlex ?? false)
const logoSending = ref(false)

// Send a poster to one specific linked server. Plex still goes through
// render.send() (a genuine server-side re-render via /api/plex/send, best
// quality); Jellyfin/Emby reuse the already-rendered client preview
// (Quirk #69's established pattern -- no second render pipeline built for
// a non-Plex destination). This intentionally means a combined "Send to All"
// can send slightly different-quality bytes to each destination (a fresh
// server-side render for Plex, the client preview for everyone else) --
// unifying that into one shared render is real, separate work, not done
// here; each target already sends the same bytes it always has.
// Why the last poster send to a server failed, so a multi-server send can
// say which server refused it and why.
const sendFailReasons: Record<string, string> = {}
async function errorDetail(res: Response): Promise<string> {
  try {
    const d = (await res.json())?.detail
    if (typeof d === 'string' && d) return d
  } catch { /* not JSON */ }
  return `error ${res.status}`
}

async function sendPosterToServer(serverId: string, ratingKey: string): Promise<boolean> {
  delete sendFailReasons[serverId]
  if (serverId === 'plex-1') {
    if (!bgUrl.value) { sendFailReasons[serverId] = 'no background to render'; return false }
    try {
      // library_id is only known for the item's OWN home Plex row -- for any
      // other linked server's Plex entry (a case that can't actually occur
      // today, since preferredPosterServer defaults Plex-first, but kept
      // correct for when it doesn't) it's passed through as undefined, which
      // render.send()/api_plex_send() already tolerate (used only for the
      // opt-in "save to asset folder on send" path, not the upload itself).
      const targetMovie = {
        ...props.movie,
        key: ratingKey,
        server_id: 'plex-1',
        library_id: ratingKey === props.movie.key ? props.movie.library_id : undefined,
      }
      // render.send() returns null (it doesn't throw) when the upload fails.
      const r = await render.send(targetMovie, bgUrl.value, logoUrl.value, optionsPayload.value, Array.from(selectedLabels.value), selectedTemplate.value, selectedPreset.value, false, null, false)
      if (!r) sendFailReasons[serverId] = (render.error.value || 'failed').replace(/^Send failed: /, '')
      return !!r
    } catch (e) {
      sendFailReasons[serverId] = e instanceof Error ? e.message : 'failed'
      return false
    }
  }
  if (!lastPreview.value) { sendFailReasons[serverId] = 'no rendered poster'; return false }
  try {
    const isTvShow = props.movie.mediaType === 'tv-show'
    const res = await fetch(`${apiBase}/api/media-server/send-poster`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        rating_key: ratingKey, image_data: lastPreview.value, is_tv: isTvShow, notify: false,
        // What the preview was rendered from, for overlay refresh tracking.
        render: {
          template_id: selectedTemplate.value, preset_id: selectedPreset.value,
          background_url: bgUrl.value, logo_url: logoUrl.value || null, options: optionsPayload.value,
          library_id: props.movie.library_id ?? null, source_server_id: props.movie.server_id || 'plex-1',
          meta_rating_key: props.movie.key, media_type: isTvShow ? 'tv' : 'movie',
          title: props.movie.title, year: props.movie.year ?? null, tmdb_id: tmdbId.value,
        },
      })
    })
    if (!res.ok) sendFailReasons[serverId] = await errorDetail(res)
    return res.ok
  } catch {
    sendFailReasons[serverId] = "couldn't reach Simposter"
    return false
  }
}

async function sendLogoToServer(serverId: string, ratingKey: string): Promise<boolean> {
  if (!logoUrl.value) return false
  try {
    const endpoint = serverId === 'plex-1' ? '/api/plex/send-logo' : '/api/media-server/send-logo'
    const body: Record<string, unknown> = serverId === 'plex-1'
      ? { rating_key: ratingKey, logo_url: logoUrl.value, is_tv: false, notify: false, library_id: props.movie.library_id ?? null }
      : { rating_key: ratingKey, image_url: logoUrl.value, is_tv: false, notify: false }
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

// Filters to whichever server_ids SendToServerModal's selection named --
// for a non-merged item (the overwhelming common case) this is always
// exactly [the item's own server], reproducing the pre-multi-server
// behavior byte-for-byte, since sendTargetIds defaults to every known
// linked server and there's only ever one.
// One notification for the whole send -- every server that took at least one
// asset, and which assets went (see services/sendNotify.ts).
function sendSummaryNotification(targets: LinkedServer[], posterOk: boolean[], logoOk: boolean[]) {
  const serverIds = targets.filter((_, i) => posterOk[i] || logoOk[i]).map(t => t.server_id)
  const assets: string[] = []
  if (posterOk.some(Boolean)) assets.push('poster')
  if (logoOk.some(Boolean)) assets.push('logo')
  void notifySendSummary({
    ratingKey: props.movie.key,
    serverIds,
    assets,
    templateId: posterOk.some(Boolean) ? selectedTemplate.value : '',
    presetId: posterOk.some(Boolean) ? selectedPreset.value : '',
    libraryId: props.movie.library_id ?? null,
    title: props.movie.title,
    year: props.movie.year ?? null,
    imageData: posterOk.some(Boolean) ? lastPreview.value : null,
    imageUrl: logoUrl.value || null, // logo-only send: show the logo
  })
}

function resolveSendTargets(): LinkedServer[] {
  const filtered = linkedServers.value.filter(s => sendTargetIds.value.has(s.server_id))
  return filtered.length > 0 ? filtered : linkedServers.value
}

const doSendLogoOnly = async () => {
  if (isApiMode.value) return
  if (!logoUrl.value) {
    notifyError('No logo selected to send.')
    return
  }
  logoSending.value = true
  try {
    const targets = resolveSendTargets()
    const results = await Promise.all(targets.map(t => sendLogoToServer(t.server_id, t.rating_key)))
    const okCount = results.filter(Boolean).length
    sendSummaryNotification(targets, results.map(() => false), results)
    if (okCount === 0) throw new Error('Failed to send logo')
    success(okCount === targets.length ? 'Logo sent!' : `Logo sent to ${okCount}/${targets.length} server(s)`)
    await fetchExistingLogo()
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Failed to send logo'
    notifyError(message)
  } finally {
    logoSending.value = false
  }
}

// Nothing previously reflected send-in-progress for the poster Send button
// while sending to a non-Plex target -- `loading` (render.loading) only
// reacts to render.preview()/save()/send()'s own requests, never the raw
// fetch() call sendPosterToServer() makes for Jellyfin/Emby. User-reported
// directly: "the button doesn't indicate when something is being sent."
const posterSending = ref(false)
// Only opens the picker modal when there's an actual choice to make
// (hasMultipleServers) -- a plain Plex item or an unlinked Jellyfin/Emby
// item sends immediately with no extra click, same as before this redesign.
function onSendClick() {
  if (hasMultipleServers.value) {
    showSendModal.value = true
    return
  }
  doSend()
}
function onSendModalConfirm(serverIds: string[]) {
  sendTargetIds.value = new Set(serverIds)
  showSendModal.value = false
  doSend()
}

const doSend = async () => {
  if (isApiMode.value) return
  if (overlayOnly.value) return doOverlayOnlySend()
  const targets = resolveSendTargets()
  if (targets.some(t => t.server_id === 'plex-1') && !bgUrl.value) {
    notifyError('No image is picked. Pick one under Image, or enter an image address.')
    return
  }
  posterSending.value = true
  try {
    const results = await Promise.all(targets.map(t => sendPosterToServer(t.server_id, t.rating_key)))
    const okCount = results.filter(Boolean).length
    // Name each server that refused the poster, and why.
    const refused = targets.filter((_, i) => !results[i])
      .map(t => `${serverTypeLabel(t.server_id)}: ${sendFailReasons[t.server_id] || 'failed'}`).join('; ')
    if (okCount === 0) throw new Error(targets.length > 1 ? `Not sent to any server (${refused})` : `Failed to send poster: ${refused.replace(/^[^:]+: /, '')}`)
    if (okCount === targets.length) success('Successfully sent poster!')
    else notifyError(`Sent to ${okCount} of ${targets.length} servers. Not sent to ${refused}`)
    followRefresh.value += 1
    let logoResults: boolean[] = targets.map(() => false)
    if (sendLogo.value && logoUrl.value) {
      logoResults = await Promise.all(targets.map(t => sendLogoToServer(t.server_id, t.rating_key)))
    }
    sendSummaryNotification(targets, results, logoResults)
    // Wait 600ms for the server(s) to process the upload, then refresh what's
    // currently being previewed and labels. The backend's send endpoints
    // already force-refresh their own poster cache as part of the send
    // itself, so this doesn't need force_refresh=true again — that would
    // just trigger a second, redundant round-trip for a cache entry that's
    // already fresh.
    await new Promise(resolve => setTimeout(resolve, 600))
    await fetchExistingPoster()
    await refreshSentThumbnails(targets.filter((_, i) => results[i]))
    await fetchExistingLogo()
    await fetchLabels()
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Failed to send poster'
    notifyError(message)
  } finally {
    posterSending.value = false
  }
}

const showRetryQueueModal = ref(false)

const onRetryQueued = () => {
  showRetryQueueModal.value = false
  success('Queued — will retry automatically once a textless poster is found.')
}

// API mode's one primary action: store the current preview as this title's pinned
// Poster API image. Capture the item identity before the await, like doPreview().
const pinning = ref(false)
const canPin = computed(() => !!lastPreview.value && lastPreviewKey.value === props.movie.key && !!tmdbId.value)
const pinToPosterApi = async () => {
  const image = lastPreview.value
  const capturedTmdbId = tmdbId.value
  if (!isApiMode.value || !image || !capturedTmdbId || pinning.value) return
  if (lastPreviewKey.value !== props.movie.key) return
  pinning.value = true
  try {
    const res = await fetch(`${apiBase}/api/poster-api/pin`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: 'movie', tmdb_id: capturedTmdbId, title: props.movie.title, image_data: image }),
    })
    if (!res.ok) {
      const text = await res.text().catch(() => '')
      throw new Error(`Pin failed (${res.status})${text ? `: ${text}` : ''}`)
    }
    success('Pinned to Poster API')
  } catch (err: unknown) {
    notifyError(err instanceof Error ? err.message : 'Pin failed')
  } finally {
    pinning.value = false
  }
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
  async () => {
    // These don't depend on each other: load them at the same time, then apply
    // the preset (which needs the images and presets).
    await Promise.all([
      fetchTmdbAssets(),
      fetchLabels(),
      fetchExistingPoster(),
      fetchExistingLogo(),
      usePlanDesign().then(() => presetService.load()),
    ])
    applyPresetOptions(selectedPreset.value)
  },
  { immediate: true }
)

watch(posterFilter, () => {
  applyPosterFilter()
})

watch(logoPreference, () => {
  applyLogoPreference()
})

const applyPresetOptions = (id: string) => {
  const p = presets.value.find((x) => x.id === id)
  if (!p?.options) return

  const o = p.options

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
  // Always from the new preset (none = none), and copies, so ticking a box
  // doesn't edit the loaded preset's own list.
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

  applyPosterFilter()
  applyLogoPreference()
}

watch(selectedPreset, (id) => {
  applyPresetOptions(id)
})

let previewTimer: ReturnType<typeof setTimeout> | null = null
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
    textBox
  ],
  () => {
    previewChangeSeq++
    previewDirty.value = true
    if (previewTimer) clearTimeout(previewTimer)
    previewTimer = setTimeout(() => {
      doPreview()
    }, 400)
  },
  { deep: true }
)
</script>

<template>
  <div class="editor-shell">
    <DesignerBar :title="movie.title" :year="movie.year" @back="$emit('close')">
      <template #links><ExternalLinksRow :media-type="movie.mediaType === 'collection' ? 'collection' : 'movie'" :tmdb-id="tmdbId" /></template>
      <template v-if="!isApiMode" #more>
        <button v-if="!overlayOnly" type="button" class="more-item" role="menuitem" :disabled="loading" @click="doSave">Save to disk</button>
        <button v-if="!overlayOnly && logoUrl && !siloCollection" type="button" class="more-item" role="menuitem" :disabled="logoSending" @click="doSendLogoOnly">Send logo only</button>
        <button v-if="props.movie.mediaType !== 'collection'" type="button" class="more-item" role="menuitem" @click="showRetryQueueModal = true">Try again later<small>Waits for a textless poster, then sends the design you pick</small></button>
      </template>
      <template #actions>
        <UiButton v-if="isApiMode" variant="primary" title="Store this preview as the Poster API image for this title" :busy="pinning" :disabled="loading || !canPin" @click="pinToPosterApi">{{ pinning ? 'Pinning...' : 'Pin to Poster API' }}</UiButton>
        <UiButton v-else-if="mxShowing" variant="primary" title="Send this title's MediUX posters now (the same as its next automatic run)" :busy="mxApplying" @click="mxApply">{{ mxApplying ? 'Starting...' : 'Apply MediUX now' }}</UiButton>
        <UiButton v-else variant="primary" :busy="posterSending" :disabled="loading || (!overlayOnly && !lastPreview && !selectedPoster)" @click="onSendClick">{{ posterSending ? 'Sending...' : sendButtonLabel }}</UiButton>
      </template>
    </DesignerBar>
    <div class="controls-sidebar">
      <div class="controls-scroll">

        <div class="preset-bar">
          <div class="preset-row">
            <label class="field-label preset-select">
              Design
              <select v-model="selectedPreset">
                <option v-if="presetLoading">Loading…</option>
                <template v-if="props.movie.mediaType === 'collection'">
                  <optgroup v-if="collectionPresetList.length" label="Collection designs">
                    <option v-for="p in collectionPresetList" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
                  </optgroup>
                  <optgroup label="Poster designs">
                    <option v-for="p in posterPresetListForCollection" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
                  </optgroup>
                </template>
                <template v-else>
                  <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
                </template>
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
          <details v-if="!overlayOnly" class="save-as">
            <summary>Save as a new design</summary>
            <div class="preset-row new-preset-row">
            <input v-model="newPresetId" type="text" placeholder="Name" class="new-preset-input" />
            <button class="save-preset-btn wide" @click="saveAsNewPreset" title="Save as a new design">Save As</button>
          </div>
          </details>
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
                <option value="backdrops">Backdrops ({{ backdrops.length }})</option>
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
                <option value="with_lang">With language tag</option>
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
              @click="selectedPoster = p.url"
            >
              <img :src="candidateThumb(p)" alt="" />
              <div class="source-badge">{{ (p.source || 'tmdb').toUpperCase() }}</div>
              <div v-if="p.mediux_creator" class="creator-badge">{{ p.mediux_creator }}</div>
            </div>
          </div>
          <p v-if="onServerPoster" class="bg-adjust-note">
            <span>{{ settings.tmdb.value.apiKey ? 'No art found for this title, so this uses the poster on your server.' : 'No TMDb key, so this uses the poster on your server.' }}
              <router-link v-if="!settings.tmdb.value.apiKey" to="/settings?tab=sources">Add a key</router-link></span>
          </p>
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
            @select="(url) => (selectedPoster = url)"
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
              Zoom and pan apply to this backdrop only and aren't saved to designs.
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
            <template v-if="props.movie.mediaType === 'collection'">
              <p class="muted-text" v-if="isTvCollection">
                A collection of shows has no artwork of its own on TMDb. Pick a show in it to use that show's posters, backdrops and logos.
              </p>
              <p class="muted-text" v-else-if="logos.length">
                Showing {{ logos.length }} franchise logo{{ logos.length === 1 ? '' : 's' }} from Fanart.tv, or import one from a specific movie below.
              </p>
              <label class="field-label">
                {{ isTvCollection ? 'Use artwork from' : 'Import Logo From Movie' }} {{ logos.length && !isTvCollection ? '(overrides the list above)' : '' }}
                <select
                  v-model="selectedCollectionMovieKey"
                  @change="importLogoFromMovie(selectedCollectionMovieKey)"
                >
                  <option :value="null">{{ isTvCollection ? 'Select a show in this collection…' : 'Select a movie in this collection…' }}</option>
                  <option v-for="m in collectionMovies" :key="m.key" :value="m.key">
                    {{ m.title }}{{ m.year ? ` (${m.year})` : '' }}
                  </option>
                </select>
              </label>
              <p class="muted-text" v-if="loadingCollectionLogo">Loading logo options…</p>
              <p class="muted-text" v-else-if="!logos.length && collectionMovies.length === 0">{{ isTvCollection ? 'No shows found in this collection.' : 'No movies found in this collection.' }}</p>
              <p class="muted-text" v-else-if="isTvCollection && !logos.length">No logo found for this show; try another, or upload one.</p>
              <p class="muted-text" v-else-if="!logos.length">No franchise logo found on Fanart.tv for this collection — try importing one from a movie instead.</p>
            </template>
            <div class="inline-controls">
              <label class="inline-field">
                <span>Language</span>
                <select v-model="logoLanguageFilter">
                  <option value="all">All</option>
                  <option value="en">English</option>
                  <option value="with_lang">With language tag</option>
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
          <EditorCard v-if="overlayConfigs.length > 0 && props.movie.mediaType !== 'collection'" title="Overlays" :default-open="true" :summary="options.overlayConfigIds.length ? `${options.overlayConfigIds.length} on` : 'None'">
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
          <details v-if="!isApiMode && linkedServers.some(s => s.server_id === 'plex-1')" class="pinned-labels">
            <summary class="pinned-labels-title">
              Labels to remove on send
              <span v-if="selectedLabels.size" class="pinned-labels-count">{{ selectedLabels.size }} selected</span>
            </summary>
            <div v-if="labels.length" class="label-chips">
              <label v-for="l in labels" :key="l" class="chip" :class="{ checked: selectedLabels.has(l) }">
                <input type="checkbox" :checked="selectedLabels.has(l)" @change="toggleLabel(l)" />
                <span>{{ l }}</span>
              </label>
            </div>
            <p v-else class="muted-text">No labels on this item</p>
          </details>
          <button class="btn-primary" :disabled="loading" @click="doPreview">Preview</button>
          <span v-if="error" class="error-text">{{ error }}</span>
        </div>

      </div>
    </div>

    <div class="preview-pane" :class="{ 'mobile-preview-small': mobilePreviewSmall }">
      <div class="preview-inner">
        <template v-if="!isApiMode">
        <PosterModeLine v-if="currentCollapsed" v-show="false" :movie="props.movie" @mode="posterMode = $event" />
        <button v-if="currentCollapsed" type="button" class="current-expand" title="Show the current poster and logo" @click="currentCollapsed = false">‹ On your server now</button>
        <div v-else class="preview-existing">
          <div class="rail-head">
            <h2>On your server now</h2>
            <button type="button" class="current-collapse" title="Hide this column" @click="currentCollapsed = true">Hide ›</button>
          </div>
          <div v-if="hasMultipleServers" class="server-toggle-row">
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
          <MediuxFollowLine :movie="props.movie" :picked="pickedMediuxPoster" :refresh="followRefresh"
            @imported="refreshCurrentPoster(); fetchExistingLogo(true)" />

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
          <PosterModeLine :movie="props.movie" class="pm-left" compact @mode="posterMode = $event" />
        </div>
        </template>

        <div class="preview-main">
          <div class="preview-header-row">
            <div class="preview-label">
              Preview<span v-if="mxShowing" class="status-badge" title="The poster MediUX sends for this title"> MediUX</span><span v-if="overlayOnly" class="status-badge" title="Server's poster + overlays: the selected design's overlays drawn on the poster that's on the server now"> Server's poster + overlays</span>
              <button type="button" class="mobile-preview-toggle" @click="toggleMobilePreview">{{ mobilePreviewSmall ? 'Larger' : 'Smaller' }}</button>
              <span v-if="loading" class="status-badge">Rendering...</span>
              <span v-else-if="lastPreview && previewDirty" class="status-badge stale" title="Settings changed since this render. It re-renders on its own after a moment; click Preview if it does not.">Not up to date</span>
              <span v-else-if="lastPreview" class="status-badge success">Up to date</span>
            </div>
            <SiloCorners />
          </div>
          <SendToServerModal
            v-if="showSendModal"
            :options="sendModalOptions"
            @close="showSendModal = false"
            @send="onSendModalConfirm"
          />
          <MediuxFirstBanner v-if="mediuxFirst" :info="mxInfo" :own="mxOwn" :busy="mxBusy" :with-overlays="posterMode === 'mediux_overlay'"
            :editor-preset="selectedPreset ? { template_id: selectedTemplate, preset_id: selectedPreset } : null" :choosing="mxChoosing" :applying="mxApplying"
            @use-overlays="mxUseEditorOverlays" @apply="mxApply" @own="mxUseOwn" />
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
            <img v-if="lastPreview" ref="previewImgRef" :src="lastPreview" alt="Preview" class="preview-img silo-cut" />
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
              <p>{{ overlayOnly ? overlayOnlyEmptyText : noArtText }}</p>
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
      </div>
    </div>
  </div>

  <AddToRetryQueueModal
    v-if="showRetryQueueModal && !isApiMode"
    :rating-key="props.movie.key"
    media-type="movie"
    :library-id="props.movie.library_id"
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
  grid-template-columns: 440px minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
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
   flex-wrap anywhere in the chain -- see the identical fix + full
   explanation in TvShowEditorPane.vue (CLAUDE.md Quirk #100's follow-up). */
.preview-header-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  box-sizing: border-box;
  margin-bottom: 8px;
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
  animation: spin-inline 0.9s linear infinite;
}
@keyframes spin-inline {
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

/* align-items deliberately flex-start, not center -- see the identical fix
   + full explanation in TvShowEditorPane.vue. overflow:auto + vertically-
   centered flex content is a known trap: an oversized child (this pane's
   content routinely exceeds its own height once a rendered poster is
   shown) gets its top clipped with no way to scroll up to it, since the
   browser computes the scrollable range around the centered position. */
.preview-pane {
  background: var(--surface-strong);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 20px;
  overflow: auto;
  height: 100%;
}

.preview-inner {
  display: flex;
  gap: 20px;
  align-items: flex-start;
  max-width: 100%;
}

.preview-existing {
  text-align: center;
}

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

.preview-label {
  font-size: var(--fs-meta);
  color: var(--muted);
  margin-bottom: 8px;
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

.existing-img {
  width: 160px;
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
}

.preview-main {
  flex: 1;
  max-width: 800px;
}

.preview-container {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 500px;
  background: var(--surface-strong);
  border-radius: 12px;
  border: 1px solid var(--border);
}

/* With a rendered poster on screen the panel's own background and border
   showed as a thin frame around it; the poster's shadow is frame enough. */
.preview-container.has-image {
  background: transparent;
  border-color: transparent;
}

.preview-img {
  max-height: 80vh;
  max-width: 100%;
  width: auto;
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
  max-height: 80vh;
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

/* Mobile responsive styles */
@media (max-width: 1200px) {
  .editor-shell {
    grid-template-columns: 380px minmax(0, 1fr);
  }

  .btn-inline {
    min-width: 80px;
    padding: 7px 10px;
    font-size: var(--fs-meta);
  }
}

@media (max-width: 900px) {
  .editor-shell {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: none;
    height: auto;
    min-height: calc(100vh - 60px);
  }

  .controls-sidebar {
    border-right: none;
    border-bottom: 1px solid var(--border);
    max-height: none;
  }

  .controls-scroll {
    max-height: none;
    padding-bottom: 80px;
  }

  .preview-pane {
    padding: 16px;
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
    min-height: 350px;
  }

  .preview-img {
    max-height: 60vh;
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

  .uniform-section {
    padding: 10px;
  }

  .uniform-title {
    font-size: var(--fs-meta);
    margin-bottom: 10px;
  }

  .label-chips {
    gap: 4px;
  }

  .chip {
    padding: 4px 8px;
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

  .save-preset-btn {
    min-width: 38px;
    height: 34px;
    padding: 8px 10px;
  }

  .reload-preset-btn {
    width: 34px;
    height: 34px;
  }

  .new-preset-input {
    padding: 8px;
    font-size: var(--fs-meta);
  }

  .preview-pane {
    padding: 12px;
    min-height: 320px;
  }

  .preview-container {
    min-height: 280px;
    border-radius: 10px;
  }

  .preview-img {
    max-height: 50vh;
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
    min-height: 250px;
  }

  .empty-preview svg {
    width: 48px;
    height: 48px;
  }

  .empty-preview p {
    font-size: var(--fs-small);
  }

  .loading-overlay p {
    font-size: var(--fs-body);
  }

  .spinner {
    width: 36px;
    height: 36px;
    border-width: 3px;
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

  .controls-sidebar,
  .controls-scroll {
    overflow: visible;
  }

  .controls-scroll {
    padding-bottom: calc(var(--bottom-bar-h, 0px) + 16px);
  }

  /* These were pinned inside the controls' own scroll area; on phones the
     page scrolls instead, and pinning them to the screen would leave little
     room under the pinned preview. */
  .editor-tabs,
  .acc-actions {
    position: static;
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

/* Three fixed areas on a computer (v2.3.0-beta.5): settings on the left, the
   preview in the middle at the window's height, and what your server has now on
   the right. Each scrolls on its own; the page doesn't. */
@media (min-width: 901px) {
  .editor-shell { height: var(--designer-h, calc(100vh - 60px)); border: 1px solid var(--border); border-radius: var(--radius-lg); }
  .preview-pane { padding: 0; overflow: hidden; align-items: stretch; min-height: 0; }
  .preview-inner { flex-direction: row; align-items: stretch; gap: 0; width: 100%; height: 100%; }
  .preview-content-wrapper { order: 1; flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; align-items: stretch; gap: 0; }
  .preview-main { order: 1; flex: 1; width: 100%; min-width: 0; min-height: 0; display: flex; flex-direction: column; align-items: center; padding: var(--space-3) var(--space-4); box-sizing: border-box; overflow: auto; }
  .preview-header-row { flex: none; margin-bottom: var(--space-2); }
  .preview-container { flex: 1 1 auto; min-height: 260px; width: auto; max-width: 100%; max-height: 1500px; aspect-ratio: 2 / 3; }
  .preview-container.has-image .preview-img, .preview-img, .placeholder-img { width: auto; height: auto; max-height: 100%; max-width: 100%; }
  .placeholder-state { width: 100%; height: 100%; }
  .preview-existing { order: 2; flex: none; width: 248px; padding: var(--space-3) var(--space-4); box-sizing: border-box; border-left: 1px solid var(--border); background: var(--surface); overflow-y: auto; text-align: left; }
  .preview-existing .existing-img, .preview-existing .existing-logo-area { width: 100%; }
  .preview-existing :deep(.pm-left) { max-width: none; width: 100%; }
  .rail-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: var(--space-3); }
  .current-collapse { margin: 0; }
  .current-expand { order: 2; align-self: stretch; border-radius: 0; border-width: 0 0 0 1px; }
}
@media (min-width: 1700px) {
  .editor-shell { grid-template-columns: 480px minmax(0, 1fr); }
  .preview-existing { width: 320px; }
}
.rail-head h2 { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
.save-as { margin-top: 8px; font-size: var(--fs-small); }
.save-as summary, .pinned-labels summary { cursor: pointer; color: var(--text-secondary); }
.save-as[open] summary, .pinned-labels[open] summary { margin-bottom: 8px; }
.pinned-labels { display: block; }
.pinned-labels-title { font-size: var(--fs-small); font-weight: 500; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .section-title { color: var(--text-primary); }
:root[data-theme='light'] .type-badge { color: var(--text-primary); }
:root[data-theme='light'] .uniform-title { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error-text { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .status-badge.stale { color: color-mix(in srgb, #ffb84d 55%, black); }
:root[data-theme='light'] .overlay-only-banner.warn { color: var(--text-primary); }
:root[data-theme='light'] .pinned-labels-count { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .acc-header:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .acc-header:hover .acc-chevron { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .existing-logo-img { padding: 8px; border-radius: var(--radius-sm); background: #1c1f26; }
</style>
