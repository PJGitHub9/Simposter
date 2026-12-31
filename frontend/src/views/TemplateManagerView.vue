<script setup lang="ts">
import SiloCorners from '@/components/ui/SiloCorners.vue'
import { templateLabel } from '@/services/templateNames'
import { nextTick, onBeforeUnmount, onMounted, ref, computed, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useNotification } from '@/composables/useNotification'
import { useSettingsStore } from '@/stores/settings'
import { fetchTmdbTrending, searchTmdb, fetchTmdbPreviewImages, type TmdbPreviewItem } from '@/services/tmdbPreview'
import PresetShareModal from '@/components/PresetShareModal.vue'
import ExportPresetsModal from '@/components/presets/ExportPresetsModal.vue'
import PresetEditForm from '@/components/presets/PresetEditForm.vue'
import ThumbArtDesigner from '@/components/ThumbArtDesigner.vue'
import PresetRefreshPrompt from '@/components/presets/PresetRefreshPrompt.vue'
import { usePresetRefreshPrompt } from '@/composables/usePresetRefreshPrompt'
import type { PresetOverlayLists } from '@/services/presetOverlayLists'
import { onBeforeRouteLeave, useRoute } from 'vue-router'
import { flash, motionOn } from '@/directives/flash'
import DesignPicture from '@/components/designs/DesignPicture.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { confirmDialog } from '@/composables/useConfirm'

type Preset = {
  id: string
  name: string
  options: Record<string, unknown>
  season_options?: Record<string, unknown>
}
type TemplatePresets = Record<string, { presets: Preset[] }>

const apiBase = getApiBase()
const settings = useSettingsStore()
const { error: showError, success: showSuccess } = useNotification()

const presets = ref<TemplatePresets>({})
const loading = ref(false)
// v1.9.117: Export presets window (pick by kind, download one file).
const showExport = ref(false)
const importing = ref(false)
const importText = ref('')
const importingDefaults = ref(false)
const fallbackPosterFilter = ref('all')
const fallbackLogoFilter = ref('all')
const fallbackLogoMode = ref('first')
const whiteLogoFallback = ref('use_next')
const languagePreference = ref('en')
const logoSource = ref('tmdb_fanart')
const languageOptions = [
  { code: 'en', label: 'English' },
  { code: 'es', label: 'Spanish' },
  { code: 'fr', label: 'French' },
  { code: 'de', label: 'German' },
  { code: 'it', label: 'Italian' },
  { code: 'pt', label: 'Portuguese' },
  { code: 'ru', label: 'Russian' },
  { code: 'ja', label: 'Japanese' },
  { code: 'ko', label: 'Korean' },
  { code: 'zh', label: 'Chinese' },
  { code: 'hi', label: 'Hindi' },
  { code: 'ar', label: 'Arabic' },
]
const savingFallback = ref(false)
const showDefaultsOpen = ref(false)
const selectedPresets = ref<Set<string>>(new Set())
const deleting = ref<string | null>(null)

// Expand/tab state for preset cards
const expandedPresets = ref<Set<string>>(new Set())
const showImportExport = ref(false)

// Preview state
const previewUrl = ref('')
const previewLoading = ref(false)
const previewError = ref('')
// kind 'show'/'season' preview on a TV show (key = the show's own key); a season
// also carries its index and renders with the preset's season settings.
type PreviewItem = {
  key: string; title: string; year?: string; tmdbId?: number; tmdbType?: 'movie' | 'tv'; posterUrl?: string
  kind?: 'movie' | 'show' | 'season'; seasonIndex?: number; seasonName?: string
}
const previewMovie = ref<PreviewItem | null>(null)
const previewTemplate = ref<{ templateId: string; presetName: string; presetId?: string } | null>(null)
const movies = ref<PreviewItem[]>([])
// No library items to preview with (server-less, or nothing scanned yet): fall back to TMDb trending + search.
const tmdbMode = ref(false)
const tmdbResults = ref<TmdbPreviewItem[]>([])
let tmdbSearchTimer: ReturnType<typeof setTimeout> | null = null
const selectedPreviewMovie = ref<PreviewItem | null>(null)
const showMovieSearch = ref(false)
const movieSearchTerm = ref('')
const movieSearchResults = computed<PreviewItem[]>(() => {
  if (tmdbMode.value) return tmdbResults.value.slice(0, 25)
  const query = movieSearchTerm.value.trim().toLowerCase()
  if (!query) return movies.value.slice(0, 25)
  return movies.value.filter((m) => (m.title || '').toLowerCase().includes(query)).slice(0, 25)
})

// Poster presets first, then thumb art, then collection art (kometa).
// v1.9.161: Backdrop sits by the other 16:9 templates, Collection (Simposter) by Kometa.
const TEMPLATE_ORDER = ['uniformlogo', 'backdrop', 'thumbart', 'titlecard', 'collection', 'kometa']
// v1.9.124: all templates always show, so an empty one still has its card
// and New preset button.
const orderedTemplates = computed(() => {
  const all: TemplatePresets = { ...(presets.value || {}) }
  for (const id of TEMPLATE_ORDER) if (!all[id]) all[id] = { presets: [] }
  return Object.entries(all).sort(([a], [b]) => {
    const ia = TEMPLATE_ORDER.indexOf(a)
    const ib = TEMPLATE_ORDER.indexOf(b)
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib) || a.localeCompare(b)
  })
})
// Each group is one template (an image type) and its presets (v1.9.123).
const templateHeading = (id: string) => templateLabel(id)

// One line under each template's heading saying what that image is.
const TEMPLATE_HELP: Record<string, string> = {
  uniformlogo: 'The 2:3 poster for movies, shows and seasons.',
  thumbart: 'The wide 16:9 image Jellyfin, Emby and Silo can show for a title.',
  titlecard: "An episode's 16:9 image: its still, the show's logo and the episode's name.",
  kometa: 'A collection poster with a flat colour background, a gradient fade and a centred logo.',
  backdrop: 'The wide background behind a title, on every server (Plex, Jellyfin, Emby and Silo). Without a backdrop design, backdrops are sent as they are.',
  collection: "A collection poster made in the poster editor. These designs show only for collections, so poster designs stay for titles.",
}
const templateHelp = (id: string) => TEMPLATE_HELP[id] || ''

// ---- The tab in the address: poster, title card, or other art designs ----
// Groups of the other tabs stay in the page (hidden), so unsaved edits survive a tab switch.
const route = useRoute()
const show = computed(() => (route.query.show === 'cards' || route.query.show === 'other' ? route.query.show : 'posters'))
const showOf = (id: string) => (id === 'uniformlogo' ? 'posters' : id === 'titlecard' ? 'cards' : 'other')
const inShow = (id: string) => showOf(id) === show.value
const shownTemplates = computed(() => orderedTemplates.value.filter(([id]) => inShow(id)))
const pageTitle = computed(() => ({ posters: 'Poster designs', cards: 'Title card designs', other: 'Other art designs' })[show.value])
const pageSubtitle = computed(() => ({
  posters: 'A design is a look you save for the 2:3 posters of movies, shows and seasons.',
  cards: "A design is a look you save for an episode's title card.",
  other: 'Saved looks (designs) for backdrops, thumb art and collection posters.',
})[show.value])
const shownCount = computed(() => shownTemplates.value.reduce((n, [, t]) => n + (t.presets?.length || 0), 0))

// Which libraries and label or tag rules pick each preset.
const presetUsage = ref<Record<string, { libraries: string[]; rules: Array<{ name: string; library: string }> }>>({})
const fetchUsage = async () => {
  try {
    const res = await fetch(`${apiBase}/api/design-impact/preset-usage`)
    if (res.ok) presetUsage.value = (await res.json()).presets || {}
  } catch { /* the cards just leave the line out */ }
}
const usedBy = (id: string) => {
  const u = presetUsage.value[id]
  return u ? [...u.libraries, ...u.rules.map(r => `${r.name} (${r.library})`)] : []
}

// ---- Jump bar (v1.9.124) ----
const activeGroup = ref<string | null>(null)
const jumpTo = (id: string) => {
  activeGroup.value = id
  const el = document.getElementById(`preset-group-${id}`)
  if (!el) return
  el.scrollIntoView({ behavior: motionOn() ? 'smooth' : 'auto', block: 'start' })
  const title = el.querySelector<HTMLElement>('.group-title')
  if (title) flash(title)
}

// ---- New preset form, one per template (v1.9.124) ----
const newFormFor = ref<string | null>(null)
const newCopyName = ref('')
const newCopyFrom = ref('')
const creatingCopy = ref(false)
const toggleNewForm = (id: string) => {
  if (newFormFor.value === id) { newFormFor.value = null; return }
  newFormFor.value = id
  newCopyName.value = ''
  newCopyFrom.value = presets.value?.[id]?.presets?.[0]?.id || ''
  if (id === 'collection') newCollectionFrom.value = collectionSourceList.value[0]?.value || ''
}
// Poster and collection presets are designed in their editors; here a new one
// starts as a copy of one you have.
const createCopyPreset = async (templateId: string) => {
  const name = newCopyName.value.trim()
  const source = (presets.value?.[templateId]?.presets || []).find((p) => p.id === newCopyFrom.value)
  if (!name || !source || creatingCopy.value) return
  creatingCopy.value = true
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'preset'
  const newId = `${slug}_${Date.now()}`
  try {
    const res = await fetch(`${apiBase}/api/presets/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_id: templateId,
        preset_id: newId,
        name,
        options: source.options,
        season_options: source.season_options ?? undefined,
      }),
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    await fetchPresets(true)
    expandedPresets.value = new Set([...expandedPresets.value, `${templateId}::${newId}`])
    showSuccess(`Created ${templateHeading(templateId).toLowerCase()} design "${name}"`)
    newCopyName.value = ''
    newFormFor.value = null
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Could not create the design')
  } finally {
    creatingCopy.value = false
  }
}

// ---- Thumb art designer (v1.9.78): live-preview editor for a thumb art preset ----
const designerPresetId = ref<string | null>(null)
// Title card presets (v1.9.86) open the same designer in its title card mode.
const designerKind = ref<'thumbart' | 'titlecard' | 'backdrop'>('thumbart')
const openDesigner = (templateId: string, presetId: string) => {
  designerKind.value = templateId === 'titlecard' ? 'titlecard' : templateId === 'backdrop' ? 'backdrop' : 'thumbart'
  designerPresetId.value = presetId
}
const onDesignerSaved = () => fetchPresets(true)

// ---- New title card preset (v1.9.86): from the defaults or another 16:9 preset ----
const newCardName = ref('')
const newCardFrom = ref('')
const creatingCard = ref(false)
const cardSourceList = computed(() => [
  ...(presets.value?.titlecard?.presets || []).map((p: Preset) => ({ value: `titlecard::${p.id}`, label: p.name || p.id })),
  ...(presets.value?.thumbart?.presets || []).map((p: Preset) => ({ value: `thumbart::${p.id}`, label: `${p.name || p.id} (thumb art)` })),
])
const createCardPreset = async () => {
  const name = newCardName.value.trim()
  if (!name || creatingCard.value) return
  creatingCard.value = true
  try {
    const [fromTpl, fromId] = newCardFrom.value ? newCardFrom.value.split('::') : [null, null]
    const res = await fetch(`${apiBase}/api/presets/titlecard-new`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, from_template_id: fromTpl, from_preset_id: fromId }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.detail || `API error ${res.status}`)
    newCardName.value = ''
    await fetchPresets(true)
    showSuccess(`Created title card design "${name}"`)
    openDesigner('titlecard', data.preset_id)
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Could not create the design')
  } finally {
    creatingCard.value = false
  }
}

// ---- New thumb art preset (v1.9.77): starts as a poster preset looks on 16:9 today ----
const newThumbName = ref('')
const newThumbFrom = ref('')
const creatingThumb = ref(false)
const posterPresetList = computed(() => presets.value?.uniformlogo?.presets || [])
const createThumbPreset = async () => {
  const name = newThumbName.value.trim()
  if (!name || creatingThumb.value) return
  creatingThumb.value = true
  try {
    const res = await fetch(`${apiBase}/api/presets/thumb-from-poster`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, from_template_id: 'uniformlogo', from_preset_id: newThumbFrom.value || null }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.detail || `API error ${res.status}`)
    newThumbName.value = ''
    await fetchPresets(true)
    expandedPresets.value = new Set([...expandedPresets.value, `thumbart::${data.preset_id}`])
    showSuccess(`Created thumb art design "${name}"`)
    openDesigner('thumbart', data.preset_id)
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Could not create the design')
  } finally {
    creatingThumb.value = false
  }
}

// ---- New backdrop preset (v1.9.161): the plain backdrop, or a copy of a 16:9 preset ----
const newBackdropName = ref('')
const newBackdropFrom = ref('')
const creatingBackdrop = ref(false)
const backdropSourceList = computed(() => [
  ...(presets.value?.backdrop?.presets || []).map((p: Preset) => ({ value: `backdrop::${p.id}`, label: p.name || p.id })),
  ...(presets.value?.thumbart?.presets || []).map((p: Preset) => ({ value: `thumbart::${p.id}`, label: `${p.name || p.id} (thumb art)` })),
])
const createBackdropPreset = async () => {
  const name = newBackdropName.value.trim()
  if (!name || creatingBackdrop.value) return
  creatingBackdrop.value = true
  try {
    const [fromTpl, fromId] = newBackdropFrom.value ? newBackdropFrom.value.split('::') : [null, null]
    const res = await fetch(`${apiBase}/api/presets/backdrop-new`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, from_template_id: fromTpl, from_preset_id: fromId }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.detail || `API error ${res.status}`)
    newBackdropName.value = ''
    await fetchPresets(true)
    expandedPresets.value = new Set([...expandedPresets.value, `backdrop::${data.preset_id}`])
    showSuccess(`Created backdrop design "${name}"`)
    openDesigner('backdrop', data.preset_id)
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Could not create the design')
  } finally {
    creatingBackdrop.value = false
  }
}

// ---- New collection preset (v1.9.161): a copy of a poster or collection preset ----
const newCollectionName = ref('')
const newCollectionFrom = ref('')
const creatingCollection = ref(false)
const collectionSourceList = computed(() => [
  ...(presets.value?.collection?.presets || []).map((p: Preset) => ({ value: `collection::${p.id}`, label: p.name || p.id })),
  ...(presets.value?.uniformlogo?.presets || []).map((p: Preset) => ({ value: `uniformlogo::${p.id}`, label: `${p.name || p.id} (poster)` })),
])
const createCollectionPreset = async () => {
  const name = newCollectionName.value.trim()
  const from = newCollectionFrom.value || collectionSourceList.value[0]?.value || ''
  if (!name || !from || creatingCollection.value) return
  creatingCollection.value = true
  try {
    const [fromTpl, fromId] = from.split('::')
    const res = await fetch(`${apiBase}/api/presets/collection-new`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, from_template_id: fromTpl, from_preset_id: fromId }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data?.detail || `API error ${res.status}`)
    newCollectionName.value = ''
    await fetchPresets(true)
    expandedPresets.value = new Set([...expandedPresets.value, `collection::${data.preset_id}`])
    showSuccess(`Created collection design "${name}"`)
    newFormFor.value = null
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Could not create the design')
  } finally {
    creatingCollection.value = false
  }
}


// ---- Preset card helpers ----
// Cards whose type-in form has unsaved edits (PresetEditForm emits dirty-change).
const dirtyPresets = ref<Set<string>>(new Set())
const setDirty = (key: string, dirty: boolean) => {
  const s = new Set(dirtyPresets.value)
  if (dirty) s.add(key)
  else s.delete(key)
  dirtyPresets.value = s
}
// After a type-in save: reload, and offer to refresh posters if its overlays changed.
const { prompt: refreshPrompt, offer: offerRefresh, close: closeRefreshPrompt } = usePresetRefreshPrompt()
const onPresetSaved = async (templateId: string, preset: Preset, lists: { before: PresetOverlayLists; after: PresetOverlayLists }) => {
  await offerRefresh(templateId, preset.id, preset.name || preset.id, lists.before, lists.after)
  await fetchPresets(true)
}
const confirmDiscard = async (key: string) =>
  !dirtyPresets.value.has(key) || await confirmDialog({
    title: `Discard unsaved changes to "${key.split('::')[1]}"?`,
    confirmLabel: 'Discard',
    danger: true,
  })

onBeforeRouteLeave(async () => {
  if (!dirtyPresets.value.size) return true
  return await confirmDialog({
    title: 'Leave without saving?',
    message: 'You have unsaved design changes.',
    confirmLabel: 'Leave',
    danger: true,
  })
})

const toggleExpand = async (key: string) => {
  if (expandedPresets.value.has(key) && !await confirmDiscard(key)) return
  const s = new Set(expandedPresets.value)
  if (s.has(key)) {
    s.delete(key)
    setDirty(key, false)
  }
  else s.add(key)
  expandedPresets.value = s
}

// Logo mode "No logo" wins: the preset may still hold a logo style from before.
const logoChoice = (opts: Record<string, unknown>) =>
  opts.logo_mode === 'none' ? 'none' : String(opts.logo_preference || opts.logo_mode || 'first')

const logoLabel = (opts: Record<string, unknown>) => {
  const mode = logoChoice(opts)
  const map: Record<string, string> = { white: 'White', color: 'Color', first: 'Any', none: 'No logo', original: 'Original', stock: 'Stock' }
  return map[mode] || mode
}

const logoChipClass = (opts: Record<string, unknown>) => {
  const mode = logoChoice(opts)
  const map: Record<string, string> = { white: 'chip-white', color: 'chip-accent', none: 'chip-muted', first: 'chip-default', original: 'chip-default', stock: 'chip-default' }
  return map[mode] || 'chip-default'
}

const posterLabel = (opts: Record<string, unknown>) => {
  const f = String(opts.poster_filter || 'all')
  const map: Record<string, string> = { all: 'Any', textless: 'Textless', text: 'With text', en: 'English', original: 'Original' }
  return map[f] || f
}

// Thumb art presets' backdrop choice (v1.9.102); unset is textless first.
const backdropLabel = (opts: Record<string, unknown>) =>
  ({ textless: 'Textless', text: 'With text', all: 'Any' } as Record<string, string>)[String(opts.backdrop_filter || 'textless')] || 'Textless'

// v1.9.124: fallback chips in words, and only for a choice that can happen
// (a "no logo" rule on a preset that uses no logo is left out).
const fallbackWord = (action: unknown) => (action === 'skip' ? 'skip' : action === 'template' ? 'other design' : null)
const fallbackChips = (templateId: string, opts: Record<string, unknown> = {}) => {
  const chips: string[] = []
  if (templateId === 'thumbart' || templateId === 'backdrop') {
    const w = fallbackWord(opts.fallbackBackdropAction)
    if (w) chips.push(`No backdrop: ${w}`)
    return chips
  }
  const filter = String(opts.poster_filter || 'all')
  const posterWord = fallbackWord(opts.fallbackPosterAction)
  if (filter !== 'all' && posterWord) {
    const what = filter === 'textless' ? 'No textless poster' : filter === 'text' ? 'No poster with text' : 'No matching poster'
    chips.push(`${what}: ${posterWord}`)
  }
  const logoWord = fallbackWord(opts.fallbackLogoAction)
  if (String(opts.logo_mode || '') !== 'none' && logoWord) chips.push(`No logo: ${logoWord}`)
  return chips
}

// Edit opens the card; a poster or collection preset also shows in the preview.
const toggleEdit = async (templateId: string, preset: Preset) => {
  const key = `${templateId}::${preset.id}`
  const opening = !expandedPresets.value.has(key)
  await toggleExpand(key)
  if (opening && expandedPresets.value.has(key) && templateId !== 'titlecard') void previewPreset(templateId, preset)
}

// Thumb art, title cards and collection art have no season posters: a preset
// started from a poster preset may still carry its season settings, unused.
const NO_SEASON_TEMPLATES = new Set(['thumbart', 'titlecard', 'kometa', 'backdrop', 'collection'])
const hasSeasonOptions = (preset: Preset) => {
  const s = preset.season_options
  return s && typeof s === 'object' && Object.keys(s).length > 0
}

// ---- End helpers ----

// The loading state (which unmounts every card) only on the first load or when asked;
// later reloads keep open cards and their unsaved edits.
const pictureStamp = ref('')
const fetchPresets = async (quiet = false) => {
  if (!quiet && !Object.keys(presets.value || {}).length) loading.value = true
  try {
    const res = await fetch(`${apiBase}/api/presets?include_thumb=1`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    // The Thumb art block shows even before the first thumb art preset exists.
    presets.value = { ...data, thumbart: data?.thumbart || { presets: [] }, titlecard: data?.titlecard || { presets: [] },
      backdrop: data?.backdrop || { presets: [] }, collection: data?.collection || { presets: [] } }
    pictureStamp.value = String(Date.now())   // asks again; only a changed design is drawn again
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Failed to load designs')
  } finally {
    loading.value = false
  }
}

// How many overlay configs/images the JSON currently in the box carries.
const importOverlayInfo = computed(() => {
  if (!importText.value.trim()) return ''
  try {
    const d = JSON.parse(importText.value)
    const o = d && d._overlays
    if (!o) return ''
    const c = (o.configs || []).length
    const a = (o.assets || []).length
    return `Includes ${c} overlay${c === 1 ? '' : 's'} and ${a} overlay image${a === 1 ? '' : 's'}.`
  } catch {
    return ''
  }
})

// Share dialog (one preset, or the selected ones)
const shareTarget = ref<{ keys: Array<{ template_id: string; preset_id: string }>; title: string } | null>(null)
const openShare = (templateId: string, preset: Preset) => {
  shareTarget.value = { keys: [{ template_id: templateId, preset_id: preset.id }], title: `"${preset.name || preset.id}"` }
}

const presetFileInput = ref<HTMLInputElement | null>(null)
const onPresetFile = async (e: Event) => {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  // A shared .zip (preset + overlay images/fonts) is imported straight away.
  if (file.name.toLowerCase().endsWith('.zip')) {
    importing.value = true
    try {
      const form = new FormData()
      form.append('file', file)
      const res = await fetch(`${apiBase}/api/presets/import-file`, { method: 'POST', body: form })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data?.detail || `API error ${res.status}`)
      await fetchPresets()
      const extras = []
      if (data.overlay_configs) extras.push(`${data.overlay_configs} overlay${data.overlay_configs === 1 ? '' : 's'}`)
      if (data.fonts_saved) extras.push(`${data.fonts_saved} font${data.fonts_saved === 1 ? '' : 's'}`)
      showSuccess(extras.length ? `Designs imported, with ${extras.join(' and ')}` : 'Designs imported')
    } catch (err) {
      showError(err instanceof Error ? err.message : 'Import failed')
    } finally {
      importing.value = false
      input.value = ''
    }
    return
  }
  try {
    const text = await file.text()
    JSON.parse(text)
    importText.value = text
    showImportExport.value = true
  } catch {
    showError('Could not read this file as JSON')
  } finally {
    input.value = ''
  }
}

const toggleSelected = (tplId: string, presetId: string) => {
  const key = `${tplId}::${presetId}`
  const set = new Set(selectedPresets.value)
  if (set.has(key)) set.delete(key)
  else set.add(key)
  selectedPresets.value = set
}

const duplicating = ref<string | null>(null)
const renamingPreset = ref<string | null>(null)
const renameValue = ref('')

const startRename = (key: string, currentName: string) => {
  renamingPreset.value = key
  renameValue.value = currentName
  // The pencil also opens the card, so its settings are ready to edit too.
  if (!expandedPresets.value.has(key)) expandedPresets.value = new Set(expandedPresets.value).add(key)
}

const saveRename = async (templateId: string, preset: Preset) => {
  const newName = renameValue.value.trim()
  renamingPreset.value = null
  if (!newName || newName === (preset.name || preset.id)) return
  // Optimistic update — show new name immediately
  const tpl = presets.value[templateId]
  const local = tpl?.presets.find(p => p.id === preset.id)
  const oldName = local?.name ?? preset.name
  if (local) local.name = newName
  try {
    const res = await fetch(`${apiBase}/api/presets/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_id: templateId,
        preset_id: preset.id,
        name: newName,
        options: preset.options,
        season_options: preset.season_options ?? undefined,
      })
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
  } catch (e) {
    // Revert on failure
    if (local) local.name = oldName ?? preset.id
    showError(e instanceof Error ? e.message : 'Rename failed')
  }
}

const cancelRename = () => { renamingPreset.value = null }

const duplicatePreset = async (templateId: string, preset: Preset) => {
  const baseName = preset.name || preset.id
  const newName = `${baseName} (Copy)`
  const newId = `${preset.id}_copy_${Date.now()}`
  duplicating.value = `${templateId}::${preset.id}`
  try {
    const res = await fetch(`${apiBase}/api/presets/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_id: templateId,
        preset_id: newId,
        name: newName,
        options: preset.options,
        season_options: preset.season_options ?? undefined,
      })
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    await fetchPresets()
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Duplicate failed')
  } finally {
    duplicating.value = null
  }
}

const presetName = (templateId: string, id: string) =>
  presets.value?.[templateId]?.presets?.find((p: Preset) => p.id === id)?.name || id

const deletePreset = async (templateId: string, presetId: string) => {
  if (!await confirmDialog({ title: `Delete design "${presetName(templateId, presetId)}"?`, confirmLabel: 'Delete', danger: true })) return
  deleting.value = `${templateId}::${presetId}`
  try {
    const res = await fetch(`${apiBase}/api/presets/delete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template_id: templateId, preset_id: presetId })
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    await fetchPresets()
    const set = new Set(selectedPresets.value)
    set.delete(`${templateId}::${presetId}`)
    selectedPresets.value = set
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Delete failed')
  } finally {
    deleting.value = null
  }
}

const handleImport = async () => {
  if (!importText.value.trim()) return
  importing.value = true
  try {
    const json = JSON.parse(importText.value)
    const res = await fetch(`${apiBase}/api/presets/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(json)
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json().catch(() => ({}))
    importText.value = ''
    await fetchPresets()
    const n = data?.overlay_configs || 0
    showSuccess(n ? `Designs imported, with ${n} overlay${n === 1 ? '' : 's'}` : 'Designs imported')
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Invalid JSON')
  } finally {
    importing.value = false
  }
}

// Same starter-preset bundle onboarding imports on first run (backend/api/presets.py's
// _DEFAULT_PRESETS_TEMPLATE) — offered here too so an existing install can pull them in
// on demand, e.g. after they were skipped/failed during onboarding, or just to get them
// back after deleting one. Merges (db.merge_presets) rather than replacing, so it's safe
// to click more than once — re-importing overwrites same-name-derived IDs with the same
// content rather than duplicating.
const handleImportDefaults = async () => {
  importingDefaults.value = true
  try {
    const res = await fetch(`${apiBase}/api/presets/default-template?refresh=true`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    const importRes = await fetch(`${apiBase}/api/presets/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    })
    if (!importRes.ok) throw new Error(`API error ${importRes.status}`)
    await fetchPresets()
    showSuccess('Imported Simposter defaults!')
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Import failed')
  } finally {
    importingDefaults.value = false
  }
}

const fetchFallback = async () => {
  try {
    const res = await fetch(`${apiBase}/api/template-fallback`)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    fallbackPosterFilter.value = data.poster_filter || 'all'
    fallbackLogoFilter.value = data.logo_filter || 'all'
    fallbackLogoMode.value = data.logo_mode || 'first'
    whiteLogoFallback.value = data.white_logo_fallback || 'use_next'
    languagePreference.value = data.language_preference || 'en'
    logoSource.value = data.logo_source || 'tmdb_fanart'
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Failed to load default settings')
  }
}

const saveFallback = async () => {
  savingFallback.value = true
  try {
    const res = await fetch(`${apiBase}/api/template-fallback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        poster_filter: fallbackPosterFilter.value,
        logo_filter: fallbackLogoFilter.value,
        logo_mode: fallbackLogoMode.value,
        white_logo_fallback: whiteLogoFallback.value,
        language_preference: languagePreference.value,
        logo_source: logoSource.value
      })
    })
    if (!res.ok) throw new Error(`API error ${res.status}`)
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Failed to save default settings')
  } finally {
    savingFallback.value = false
  }
}

const fetchMovies = async () => {
  try {
    const res = await fetch(`${apiBase}/api/movies`)
    if (res.ok) {
      const data = await res.json()
      const list = Array.isArray(data) ? data.map((m: { key: string; title: string }) => ({ key: m.key, title: m.title })) : []
      movies.value = list
      if (selectedPreviewMovie.value && !list.some((m) => m.key === selectedPreviewMovie.value?.key))
        selectedPreviewMovie.value = null
    }
  } catch { /* ignore */ }
  if (!movies.value.length) {
    const trending = await fetchTmdbTrending('movie')
    if (trending.length) {
      tmdbMode.value = true
      movies.value = trending
      tmdbResults.value = trending
    }
  }
}

watch(movieSearchTerm, (term) => {
  if (!tmdbMode.value) return
  if (tmdbSearchTimer) clearTimeout(tmdbSearchTimer)
  tmdbSearchTimer = setTimeout(async () => {
    const q = term.trim()
    tmdbResults.value = q.length >= 2 ? await searchTmdb(q, 'movie') : movies.value as TmdbPreviewItem[]
  }, 300)
})

// TV shows for "Random show" / "Random season": the TV libraries, else TMDb's
// trending shows (no media server). Seasons need a library show.
const shows = ref<PreviewItem[]>([])
const showsFromLibrary = ref(false)
const pickingSeason = ref(false)
const fetchShows = async () => {
  try {
    const res = await fetch(`${apiBase}/api/tv-shows`)
    if (res.ok) {
      const data = await res.json()
      shows.value = Array.isArray(data)
        ? data.map((m: { key: string; title: string; year?: string | number }) => ({ key: m.key, title: m.title, year: m.year ? String(m.year) : undefined, kind: 'show' as const }))
        : []
      showsFromLibrary.value = shows.value.length > 0
    }
  } catch { /* ignore */ }
  if (!shows.value.length) {
    const trending = await fetchTmdbTrending('tv')
    shows.value = trending.map((t) => ({ ...t, kind: 'show' as const }))
  }
}

const randomOf = <T,>(list: T[]): T | null => (list.length ? list[Math.floor(Math.random() * list.length)] ?? null : null)

const setPreviewItem = (item: PreviewItem | null) => {
  selectedPreviewMovie.value = item
  previewMovie.value = item
  previewUrl.value = ''
  previewError.value = ''
}

const useRandomPreviewShow = () => {
  const show = randomOf(shows.value)
  if (show) setPreviewItem({ ...show, kind: 'show' })
}

// A random show's random season (Specials skipped). A few shows are tried in
// case one has no regular seasons.
const useRandomPreviewSeason = async () => {
  if (!showsFromLibrary.value || pickingSeason.value) return
  pickingSeason.value = true
  try {
    for (let attempt = 0; attempt < 5; attempt++) {
      const show = randomOf(shows.value)
      if (!show) break
      const res = await fetch(`${apiBase}/api/tv-show/${encodeURIComponent(show.key)}/seasons`)
      if (!res.ok) continue
      const data = await res.json()
      const seasons = (Array.isArray(data?.seasons) ? data.seasons : [])
        .filter((x: { index?: number }) => typeof x.index === 'number' && x.index > 0)
      const season = randomOf<{ index: number; title?: string }>(seasons)
      if (!season) continue
      setPreviewItem({ ...show, kind: 'season', seasonIndex: season.index, seasonName: season.title, title: `${show.title} - Season ${season.index}` })
      return
    }
    previewError.value = 'No show with seasons found to preview'
  } finally {
    pickingSeason.value = false
  }
}

// v1.9.124: one "Preview on" choice and an Another button replace four buttons.
// A change renders the preset that is in the preview again, on the new title.
const previewSource = ref<'movie' | 'show' | 'season' | 'pick'>('movie')
const rerenderPreview = async () => {
  const tpl = previewTemplate.value
  const preset = tpl ? (presets.value[tpl.templateId]?.presets || []).find((x) => x.id === tpl.presetId) : null
  if (tpl && preset && previewMovie.value) await previewPreset(tpl.templateId, preset)
}
const anotherPreview = async () => {
  const src = previewSource.value
  if (src === 'pick') { movieSearchTerm.value = ''; showMovieSearch.value = true; return }
  if (src === 'season') await useRandomPreviewSeason()
  else if (src === 'show') useRandomPreviewShow()
  else useRandomPreviewMovie()
  await rerenderPreview()
}

const pickRandomMovie = () =>
  movies.value.length ? movies.value[Math.floor(Math.random() * movies.value.length)] || null : null

const resolvePreviewMovie = () => {
  // A picked show/season stays until something else is picked.
  if (selectedPreviewMovie.value?.kind === 'show' || selectedPreviewMovie.value?.kind === 'season') return selectedPreviewMovie.value
  // TMDb mode: a search pick isn't in the trending list, so don't look it up there.
  if (tmdbMode.value && selectedPreviewMovie.value?.tmdbId) return selectedPreviewMovie.value
  if (selectedPreviewMovie.value) {
    const match = movies.value.find((m) => m.key === selectedPreviewMovie.value?.key)
    if (match) return match
    selectedPreviewMovie.value = null
  }
  return pickRandomMovie()
}

const selectPreviewMovie = (movie: PreviewItem) => {
  selectedPreviewMovie.value = movie
  previewMovie.value = movie
  previewUrl.value = ''
  previewError.value = ''
  showMovieSearch.value = false
  movieSearchTerm.value = ''
  void rerenderPreview()
}

// Like Random show/season: the picked movie is shown in the "Using" chip and
// kept for the next ▶ until something else is picked.
const useRandomPreviewMovie = () => {
  const movie = pickRandomMovie()
  if (movie) setPreviewItem({ ...movie, kind: 'movie' })
}

const clearSelectedPreviewMovie = () => {
  selectedPreviewMovie.value = null
  previewUrl.value = ''
  previewError.value = ''
}

// Kometa presets are collection templates -- they have no photo background
// (a flat color/texture canvas from the preset's own options), so previewing
// one over a random movie poster was misleading. Sample a collection's title
// for {title} text instead; the logo is the preset's own saved one, if any.
const collectionTitles = ref<string[]>([])
const fetchCollectionTitles = async () => {
  if (collectionTitles.value.length) return
  try {
    const res = await fetch(`${apiBase}/api/collections`)
    if (res.ok) {
      const data = await res.json()
      collectionTitles.value = Array.isArray(data) ? data.map((c: { title?: string }) => c.title || '').filter(Boolean) : []
    }
  } catch { /* ignore -- falls back to a generic title */ }
}

const previewThumbPreset = async (preset: Preset, templateId: 'thumbart' | 'backdrop' = 'thumbart') => {
  const movie = resolvePreviewMovie()
  if (!movie) { previewError.value = 'No movies available to preview'; return }
  const isShow = movie.kind === 'show' || movie.kind === 'season'
  const showTitle = movie.kind === 'season' ? movie.title.replace(/ - Season \d+$/, '') : movie.title
  previewMovie.value = movie
  previewTemplate.value = { templateId, presetName: preset.name || preset.id, presetId: preset.id }
  previewUrl.value = ''
  previewLoading.value = true
  previewError.value = ''
  try {
    // A season preview item carries its show's key: thumb art uses the show's backdrop.
    const ratingKey = movie.tmdbId ? null : movie.key
    const res = await fetch(`${apiBase}/api/batch-thumb-preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        rating_key: ratingKey,
        template_id: templateId,
        preset_id: preset.id,
        is_tv: movie.tmdbId ? movie.tmdbType === 'tv' : isShow,
        tmdb_id: movie.tmdbId || null,
        title: showTitle,
        year: movie.year ? String(movie.year) : null,
      }),
    })
    if (!res.ok) {
      let message = `Preview failed (${res.status})`
      try { const err = await res.json(); if (err?.detail) message = err.detail } catch { /* ignore */ }
      throw new Error(message)
    }
    const data = await res.json()
    previewUrl.value = `data:image/jpeg;base64,${data.image_base64}`
  } catch (e) {
    previewError.value = e instanceof Error ? e.message : 'Preview failed'
  } finally {
    previewLoading.value = false
  }
}

const previewPreset = async (templateId: string, preset: Preset) => {
  if (templateId === 'thumbart') return previewThumbPreset(preset)
  if (templateId === 'backdrop') return previewThumbPreset(preset, 'backdrop')
  if (templateId === 'titlecard') return openDesigner('titlecard', preset.id)
  const isKometa = templateId === 'kometa'
  let movie: PreviewItem | null
  if (isKometa) {
    await fetchCollectionTitles()
    const titles = collectionTitles.value
    const title = titles.length ? titles[Math.floor(Math.random() * titles.length)] || 'Sample Collection' : 'Sample Collection'
    movie = { key: '', title }
  } else {
    movie = resolvePreviewMovie()
    if (!movie) { previewError.value = 'No movies available to preview'; return }
  }
  const isShow = !isKometa && (movie.kind === 'show' || movie.kind === 'season')
  const seasonIndex = movie.kind === 'season' ? movie.seasonIndex : undefined
  // The show's own name for {title}; a season's preview title adds " - Season N".
  const showTitle = movie.kind === 'season' ? movie.title.replace(/ - Season \d+$/, '') : movie.title
  previewMovie.value = movie
  previewTemplate.value = { templateId, presetName: preset.name || preset.id, presetId: preset.id }
  previewUrl.value = ''
  previewLoading.value = true
  previewError.value = ''
  const kometaLogo = isKometa && typeof preset.options?.kometa_logo_url === 'string' && preset.options.kometa_logo_url
    ? (preset.options.kometa_logo_url.startsWith('/') ? `${apiBase}${preset.options.kometa_logo_url}` : preset.options.kometa_logo_url)
    : null
  try {
    let backgroundUrl = isKometa ? '' : `${apiBase}/api/${isShow ? 'tv-show' : 'movie'}/${movie.key}/poster`
    let logoUrl: string | null = kometaLogo
    if (!isKometa && movie.tmdbId) {
      // TMDb-sourced item (no library): poster/logo come from TMDb, never a rating_key.
      const imgs = await fetchTmdbPreviewImages(movie as TmdbPreviewItem)
      backgroundUrl = imgs.background
      logoUrl = imgs.logo
    }
    const res = await fetch(`${apiBase}/api/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_id: templateId,
        background_url: backgroundUrl,
        logo_url: logoUrl,
        // A season renders with the preset's season settings (merged like the
        // backend's resolve_season_options) plus its {season} text.
        options: seasonIndex !== undefined
          ? { ...(preset.options || {}), ...(preset.season_options || {}), season_text: `Season ${seasonIndex}`, season_number: String(seasonIndex), season_name: movie.seasonName || '', season_show_tmdb_id: movie.tmdbId || null }
          : preset.options || {},
        season_index: seasonIndex,
        preset_id: preset.id,
        movie_title: showTitle,
        movie_year: movie.year || undefined,
        // TMDb-sourced item: its id and type, so overlays can look up ratings, lists, etc.
        tmdb_id: movie.tmdbId || undefined,
        is_tv: isShow || (movie.tmdbId ? movie.tmdbType === 'tv' : undefined),
        disableOverlayCache: !settings.performance.value.useOverlayCache,
        skip_fallback: true,
      })
    })
    if (!res.ok) {
      let message = `Preview failed (${res.status})`
      try { const err = await res.json(); if (err?.detail) message = err.detail } catch { /* ignore */ }
      throw new Error(message)
    }
    const data = await res.json()
    previewUrl.value = `data:image/jpeg;base64,${data.image_base64}`
  } catch (e) {
    previewError.value = e instanceof Error ? e.message : 'Preview failed'
  } finally {
    previewLoading.value = false
  }
}

// "Edit overlays" beside a poster plan: /designs/designs?open=uniformlogo:<design>
// opens that design at its Overlays tab.
const linkedKey = ref('')
const openFromLink = async () => {
  const [tpl, ...rest] = String(route.query.open || '').split(':')
  const id = rest.join(':')
  const preset = tpl && presets.value?.[tpl]?.presets?.find((p: Preset) => p.id === id)
  if (!tpl || !preset || !inShow(tpl)) return
  linkedKey.value = `${tpl}::${id}`
  if (!expandedPresets.value.has(linkedKey.value)) expandedPresets.value = new Set(expandedPresets.value).add(linkedKey.value)
  await nextTick()
  document.querySelector('.preset-card.expanded')?.scrollIntoView({ block: 'start' })
}
onMounted(async () => {
  fetchUsage()
  await fetchPresets()
  await openFromLink()
  await fetchFallback()
  await fetchMovies()
  await fetchShows()
  autoPreview()
})

// Another tab: its own preview, and no half-filled New preset form.
watch(show, () => {
  newFormFor.value = null
  activeGroup.value = null
  showDefaultsOpen.value = false
  previewTemplate.value = null
  previewUrl.value = ''
  previewError.value = ''
  autoPreview()
})

// v1.9.110: the preset row's "More" menu.
const openMenu = ref<string | null>(null)
const toggleMenu = (key: string) => { openMenu.value = openMenu.value === key ? null : key }
const closeMenu = () => { openMenu.value = null }
const onMenuKey = (e: KeyboardEvent) => { if (e.key === 'Escape') closeMenu() }
onMounted(() => { document.addEventListener('click', closeMenu); document.addEventListener('keydown', onMenuKey) })
onBeforeUnmount(() => { document.removeEventListener('click', closeMenu); document.removeEventListener('keydown', onMenuKey) })

// v1.9.110: show the first poster preset straight away instead of an empty box.
function autoPreview() {
  if (previewTemplate.value) return
  for (const [templateId, tpl] of shownTemplates.value) {
    // Title cards open in their designer; collection art needs a collection.
    if (['titlecard', 'kometa', 'collection'].includes(templateId)) continue
    const first = tpl?.presets?.[0]
    if (first) { previewPreset(templateId, first); return }
  }
}

// Silo shows posters and 16:9 pictures as cards; logos and square art aren't cut.
function siloShape(e: Event) {
  const img = e.target as HTMLImageElement
  const ratio = img.naturalWidth / (img.naturalHeight || 1)
  img.classList.toggle('silo-cut', ratio < 0.8 || (ratio > 1.6 && ratio < 1.9))
  img.classList.toggle('wide', ratio > 1.6)
}
</script>

<template>
  <div class="template-manager">
    <PageHeader flush :title="pageTitle" :subtitle="pageSubtitle">
      <template #actions>
        <button class="secondary" @click="showImportExport = true" title="Open an exported .json or .zip, paste design JSON, or add Simposter's starter designs">Import</button>
        <button class="secondary" @click="showExport = true" title="Download designs as one file: poster, thumb art, title card and collection designs">
          {{ selectedPresets.size > 0 ? `Export ${selectedPresets.size} selected` : 'Export' }}
        </button>
      </template>
    </PageHeader>

    <!-- Jump bar (v1.9.124): every template with its count; a click scrolls to it. -->
    <nav v-if="!loading && shownTemplates.length > 1" class="jump-bar" aria-label="Design groups">
      <button
        v-for="[templateId, tpl] in shownTemplates"
        :key="`jump-${templateId}`"
        type="button"
        class="jump-chip"
        :class="{ on: activeGroup === templateId }"
        @click="jumpTo(String(templateId))"
      >
        {{ templateHeading(templateId) }} <span class="jump-count">{{ tpl.presets?.length || 0 }}</span>
      </button>
      <span class="jump-total">{{ shownCount }} design{{ shownCount === 1 ? '' : 's' }}</span>
    </nav>

    <div class="layout" :class="{ single: show === 'cards' }">
      <div class="column">

        <div v-if="loading" class="section loading">Loading designs…</div>
        <template v-else>
          <!-- One card per template, all in the same shape (v1.9.124): heading,
               count, what it's for and a New preset button. -->
          <section
            v-for="[templateId, tpl] in orderedTemplates"
            :id="`preset-group-${templateId}`"
            v-show="inShow(String(templateId))"
            :key="templateId"
            class="section template-block"
          >
            <div class="template-header">
              <h3 class="group-title">{{ templateHeading(templateId) }}</h3>
              <span class="count">{{ tpl.presets?.length || 0 }} design{{ tpl.presets?.length === 1 ? '' : 's' }}</span>
              <button
                class="tiny new-btn"
                :class="tpl.presets?.length ? 'secondary' : 'primary'"
                :aria-expanded="newFormFor === templateId"
                @click="toggleNewForm(String(templateId))"
              >{{ newFormFor === templateId ? 'Cancel' : 'New design' }}</button>
            </div>
            <p class="group-help">{{ templateHelp(String(templateId)) }}</p>

            <!-- New preset form, only after New preset is clicked. -->
            <div v-if="newFormFor === templateId" class="new-form">
              <template v-if="templateId === 'thumbart'">
                <div class="thumb-new-row">
                  <input v-model="newThumbName" class="thumb-new-name" placeholder="New design name" aria-label="New thumb art design name" @keydown.enter="createThumbPreset" />
                  <select v-model="newThumbFrom" aria-label="Start from poster design">
                    <option value="">Start from the defaults</option>
                    <option v-for="p in posterPresetList" :key="p.id" :value="p.id">Start from {{ p.name || p.id }}</option>
                  </select>
                  <button class="primary tiny" :disabled="!newThumbName.trim() || creatingThumb" @click="createThumbPreset">
                    {{ creatingThumb ? 'Creating…' : 'Create' }}
                  </button>
                </div>
                <p class="new-form-help">Starting from a poster design makes it look the way that design looks as thumb art today.</p>
              </template>
              <template v-else-if="templateId === 'backdrop'">
                <div class="thumb-new-row">
                  <input v-model="newBackdropName" class="thumb-new-name" placeholder="New design name" aria-label="New backdrop design name" @keydown.enter="createBackdropPreset" />
                  <select v-model="newBackdropFrom" aria-label="Start from">
                    <option value="">Start from the plain backdrop</option>
                    <option v-for="o in backdropSourceList" :key="o.value" :value="o.value">Start from {{ o.label }}</option>
                  </select>
                  <button class="primary tiny" :disabled="!newBackdropName.trim() || creatingBackdrop" @click="createBackdropPreset">
                    {{ creatingBackdrop ? 'Creating…' : 'Create' }}
                  </button>
                </div>
                <p class="new-form-help">Use it in Settings, Library groups, Other art (Backdrop) or in Batch Edit next to Backdrops.</p>
              </template>
              <template v-else-if="templateId === 'collection'">
                <div v-if="collectionSourceList.length" class="thumb-new-row">
                  <input v-model="newCollectionName" class="thumb-new-name" placeholder="New design name" aria-label="New collection design name" @keydown.enter="createCollectionPreset" />
                  <select v-model="newCollectionFrom" aria-label="Start from">
                    <option value="" disabled>Start from…</option>
                    <option v-for="o in collectionSourceList" :key="o.value" :value="o.value">Start from {{ o.label }}</option>
                  </select>
                  <button class="primary tiny" :disabled="!newCollectionName.trim() || creatingCollection" @click="createCollectionPreset">
                    {{ creatingCollection ? 'Creating…' : 'Create' }}
                  </button>
                </div>
                <p class="new-form-help">This copies a poster or collection design, to change here. You can also open a collection on a library's Collections page, choose Simposter, set the look and click Save As.</p>
              </template>
              <template v-else-if="templateId === 'titlecard'">
                <div class="thumb-new-row">
                  <input v-model="newCardName" class="thumb-new-name" placeholder="New design name" aria-label="New title card design name" @keydown.enter="createCardPreset" />
                  <select v-model="newCardFrom" aria-label="Start from">
                    <option value="">Start from the defaults</option>
                    <option v-for="o in cardSourceList" :key="o.value" :value="o.value">Start from {{ o.label }}</option>
                  </select>
                  <button class="primary tiny" :disabled="!newCardName.trim() || creatingCard" @click="createCardPreset">
                    {{ creatingCard ? 'Creating…' : 'Create' }}
                  </button>
                </div>
                <p class="new-form-help">Make a season's cards from the show's Title cards section.</p>
              </template>
              <template v-else>
                <div v-if="tpl.presets?.length" class="thumb-new-row">
                  <input v-model="newCopyName" class="thumb-new-name" placeholder="New design name" :aria-label="`New ${templateHeading(templateId)} design name`" @keydown.enter="createCopyPreset(String(templateId))" />
                  <select v-model="newCopyFrom" aria-label="Start from">
                    <option v-for="p in tpl.presets" :key="p.id" :value="p.id">Start from {{ p.name || p.id }}</option>
                  </select>
                  <button class="primary tiny" :disabled="!newCopyName.trim() || creatingCopy" @click="createCopyPreset(String(templateId))">
                    {{ creatingCopy ? 'Creating…' : 'Create' }}
                  </button>
                </div>
                <p class="new-form-help">
                  <template v-if="tpl.presets?.length">This copies a design you have, to change here. </template>
                  <template v-if="templateId === 'kometa'">To design one from scratch, open a collection on a library's Collections page, choose Kometa, set the look and click Save As.</template>
                  <template v-else>To design one from scratch, open any title in the poster editor, set the look and click Save As.</template>
                </p>
              </template>
            </div>

            <p v-if="!tpl.presets?.length && newFormFor !== templateId" class="group-empty">No {{ templateHeading(templateId).replace(/^./, c => c.toLowerCase()) }} designs yet.</p>

            <div v-if="tpl.presets?.length" class="preset-cards">
                <div
                  v-for="(preset, i) in tpl.presets"
                  :key="preset.id"
                  class="preset-card"
                  :style="{ '--i': i }"
                  :class="{
                    expanded: expandedPresets.has(`${templateId}::${preset.id}`),
                    selected: selectedPresets.has(`${templateId}::${preset.id}`)
                  }"
                >
                  <!-- Card header row -->
                  <div class="preset-card-header">
                    <label class="checkbox" @click.stop>
                      <input
                        type="checkbox"
                        :checked="selectedPresets.has(`${templateId}::${preset.id}`)"
                        @change="toggleSelected(templateId, preset.id)"
                      />
                    </label>

                    <DesignPicture :template-id="String(templateId)" :preset-id="preset.id" :name="preset.name || preset.id" :stamp="pictureStamp" @open="previewPreset(templateId, preset)" />

                    <div class="preset-card-title">
                      <template v-if="renamingPreset === `${templateId}::${preset.id}`">
                        <input
                          class="rename-input"
                          v-model="renameValue"
                          @keydown.enter="saveRename(templateId, preset)"
                          @keydown.esc="cancelRename"
                          @blur="saveRename(templateId, preset)"
                          @click.stop
                          autofocus
                        />
                      </template>
                      <template v-else>
                        <span class="preset-name" @click="toggleEdit(String(templateId), preset)">{{ preset.name || preset.id }}</span>
                      </template>
                      <div v-if="usedBy(preset.id).length" class="used-by" :title="`Used by ${usedBy(preset.id).join(', ')}`">Used by {{ usedBy(preset.id).slice(0, 2).join(', ') }}{{ usedBy(preset.id).length > 2 ? ` and ${usedBy(preset.id).length - 2} more` : '' }}</div>
                    </div>

                    <!-- Summary chips -->
                    <div class="preset-chips" @click="toggleEdit(String(templateId), preset)">
                      <span class="chip" :class="logoChipClass(preset.options)">
                        <span class="chip-key">Logo</span>
                        <span class="chip-val">{{ logoLabel(preset.options) }}</span>
                      </span>
                      <span v-if="templateId !== 'thumbart' && templateId !== 'titlecard' && templateId !== 'backdrop'" class="chip chip-default">
                        <span class="chip-key">Poster</span>
                        <span class="chip-val">{{ posterLabel(preset.options) }}</span>
                      </span>
                      <span v-if="templateId === 'thumbart' || templateId === 'backdrop'" class="chip chip-default">
                        <span class="chip-key">Backdrop</span>
                        <span class="chip-val">{{ backdropLabel(preset.options) }}</span>
                      </span>
                      <span v-if="preset.options.text_overlay_enabled" class="chip chip-accent">Text overlay</span>
                      <span v-if="hasSeasonOptions(preset) && !NO_SEASON_TEMPLATES.has(templateId)" class="chip chip-season" title="Season posters use this design's own season settings">Own season look</span>
                      <span v-for="fb in fallbackChips(String(templateId), preset.options)" :key="fb" class="chip chip-warn" :title="`What happens when a title is missing artwork: ${fb}`">{{ fb }}</span>
                    </div>

                    <!-- v1.9.110: Preview and Edit say what they do; the rest
                         (Delete last) sit in the "More" menu. -->
                    <span v-if="previewTemplate?.templateId === templateId && previewTemplate?.presetId === preset.id && (previewUrl || previewLoading)" class="in-preview">In preview</span>
                    <div class="preset-actions">
                      <button class="act-btn" @click.stop="previewPreset(templateId, preset)">Preview</button>
                      <button v-if="templateId === 'thumbart' || templateId === 'titlecard' || templateId === 'backdrop'" class="act-btn design-btn" @click.stop="openDesigner(templateId, preset.id)" :title="templateId === 'titlecard' ? 'Open in the title card designer' : templateId === 'backdrop' ? 'Open in the backdrop designer' : 'Open in the thumb art designer'">Open designer</button>
                      <button class="act-btn" :aria-expanded="expandedPresets.has(`${templateId}::${preset.id}`)" @click.stop="toggleEdit(String(templateId), preset)">{{ expandedPresets.has(`${templateId}::${preset.id}`) ? 'Close' : ['thumbart', 'titlecard', 'backdrop'].includes(String(templateId)) ? 'All values' : 'Edit' }}</button>
                      <div class="more-wrap">
                        <button class="act-btn more-btn" :aria-label="`More for ${preset.name || preset.id}`" aria-haspopup="menu" :aria-expanded="openMenu === `${templateId}::${preset.id}`" @click.stop="toggleMenu(`${templateId}::${preset.id}`)">
                          <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>
                        </button>
                        <div v-if="openMenu === `${templateId}::${preset.id}`" class="more-menu" role="menu" @click.stop>
                          <button role="menuitem" @click="openMenu = null; startRename(`${templateId}::${preset.id}`, preset.name || preset.id)">Rename</button>
                          <button role="menuitem" :disabled="duplicating === `${templateId}::${preset.id}`" @click="openMenu = null; duplicatePreset(templateId, preset)">Duplicate</button>
                          <button role="menuitem" @click="openMenu = null; openShare(String(templateId), preset)">Share as a file</button>
                          <div class="more-sep" aria-hidden="true"></div>
                          <button role="menuitem" class="danger" :disabled="deleting === `${templateId}::${preset.id}`" @click="openMenu = null; deletePreset(templateId, preset.id)">Delete…</button>
                        </div>
                      </div>
                    </div>
                  </div>

                  <!-- Expanded body -->
                  <div v-if="expandedPresets.has(`${templateId}::${preset.id}`)" class="preset-card-body">
                    <div class="preset-id-line">Design ID <code>{{ preset.id }}</code></div>
                    <PresetEditForm
                      :template-id="String(templateId)"
                      :preset="preset as any"
                      :all-presets="presets"
                      :start-group="linkedKey === `${templateId}::${preset.id}` ? 'overlays' : undefined"
                      @saved="(lists: { before: PresetOverlayLists; after: PresetOverlayLists }) => onPresetSaved(String(templateId), preset, lists)"
                      @dirty-change="(d: boolean) => setDirty(`${templateId}::${preset.id}`, d)"
                    />
                  </div>
                </div>
              </div>
          </section>
        </template>

        <!-- Image and logo defaults (collapsible) -->
        <div class="section">
          <button class="section-toggle" @click="showDefaultsOpen = !showDefaultsOpen">
            <div class="toggle-left">
              <h3>Image and logo defaults</h3>
              <span class="help">How Simposter picks the poster image and logo a design is drawn on</span>
            </div>
            <svg class="acc-chevron" :class="{ open: showDefaultsOpen }" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>
          <div v-show="showDefaultsOpen" class="defaults-body">
            <h4 class="defaults-group">Every render</h4>
            <p class="help defaults-group-help">Used by the editor, Batch Edit, webhooks and scheduled renders alike.</p>
            <div class="grid preferences-grid">
              <label>
                <span class="label-text">Language preference (TMDb)</span>
                <select v-model="languagePreference">
                  <option v-for="lang in languageOptions" :key="lang.code" :value="lang.code">{{ lang.label }} ({{ lang.code }})</option>
                </select>
                <span class="help small">The language Simposter asks TMDb for when it fetches posters and logos.</span>
              </label>
              <label>
                <span class="label-text">Logo source priority</span>
                <select v-model="logoSource">
                  <option value="tmdb">TMDb only</option>
                  <option value="fanart">Fanart.tv only</option>
                  <option value="tmdb_fanart">TMDb first, Fanart fallback (recommended)</option>
                  <option value="fanart_tmdb">Fanart first, TMDb fallback</option>
                  <option value="both">Both merged (all results)</option>
                </select>
                <span class="help small">Where logos come from. Also copied into a design the first time it's saved; a design with its own source keeps it.</span>
              </label>
              <label>
                <span class="label-text">White logo fallback</span>
                <select v-model="whiteLogoFallback">
                  <option value="use_next">Use next available logo</option>
                  <option value="skip">Render without logo</option>
                </select>
                <span class="help small">What to do when a design asks for a white logo and the title has none.</span>
              </label>
            </div>
            <h4 class="defaults-group">Starting values</h4>
            <p class="help defaults-group-help">Only used to fill in new designs and the editor. Changing them doesn't change designs you've already saved.</p>
            <div class="grid preferences-grid">
              <label>
                <span class="label-text">Poster filter</span>
                <select v-model="fallbackPosterFilter">
                  <option value="all">All posters (no filter)</option>
                  <option value="en">English only</option>
                  <option value="original">Original language only</option>
                  <option value="no_text">Textless only</option>
                </select>
                <span class="help small">Copied into a design the first time it's saved, and the editor's starting poster filter.</span>
              </label>
              <label>
                <span class="label-text">Logo filter</span>
                <select v-model="fallbackLogoFilter">
                  <option value="all">All logos (no filter)</option>
                  <option value="en">English only</option>
                  <option value="original">Original language only</option>
                </select>
                <span class="help small">The editor's starting logo filter. Not used by batch or webhook renders.</span>
              </label>
              <label>
                <span class="label-text">Logo selection</span>
                <select v-model="fallbackLogoMode">
                  <option value="first">First available</option>
                  <option value="white">White / light (low saturation)</option>
                  <option value="color">Colored (high saturation)</option>
                  <option value="none">No logo</option>
                </select>
                <span class="help small">Copied into a design the first time it's saved.</span>
              </label>
            </div>
            <div class="actions" style="justify-content: flex-end; margin-top: 4px;">
              <button class="primary" type="button" @click="saveFallback" :disabled="savingFallback">
                {{ savingFallback ? 'Saving…' : 'Save' }}
              </button>
            </div>
          </div>
        </div>

      </div><!-- /column -->

      <!-- Preview panel -->
      <div v-if="show !== 'cards'" class="section preview-panel">
        <div class="section-header">
          <h3>Preview</h3>
          <span class="help">Click Preview on any design</span>
        </div>
        <div class="preview-controls">
          <div class="preview-on">
            <label for="preview-source">Preview on</label>
            <select id="preview-source" v-model="previewSource" @change="anotherPreview">
              <option value="movie" :disabled="movies.length === 0">A random movie</option>
              <option value="show" :disabled="shows.length === 0">A random show</option>
              <option value="season" :disabled="!showsFromLibrary">A random season{{ showsFromLibrary ? '' : ' (needs a TV library)' }}</option>
              <option value="pick" :disabled="movies.length === 0">Pick a movie…</option>
            </select>
            <button class="secondary tiny" @click="anotherPreview" :disabled="pickingSeason || previewLoading">
              {{ pickingSeason ? 'Picking…' : previewSource === 'pick' ? 'Pick…' : 'Another' }}
            </button>
          </div>
          <div v-if="selectedPreviewMovie" class="selected-movie-chip">
            <span class="chip-label">Using</span>
            <span class="chip-title">{{ selectedPreviewMovie.title }}</span>
            <button class="icon-btn tiny" @click="clearSelectedPreviewMovie" title="Clear">×</button>
          </div>
          <SiloCorners />
        </div>
        <div class="preview-box">
          <div v-if="previewLoading" class="loading-state">
            <div class="spinner"></div>
            <p>Rendering…</p>
          </div>
          <div v-else-if="previewError" class="error-state"><p>{{ previewError }}</p></div>
          <div v-else-if="previewUrl" class="preview-content">
            <img :src="previewUrl" alt="Preview" class="preview-img" @load="siloShape" />
            <div class="preview-info">
              <div class="preview-details">
                <p class="preview-template" v-if="previewTemplate">
                  <strong>{{ templateLabel(previewTemplate.templateId) }}</strong> / {{ previewTemplate.presetName }}
                </p>
                <p class="preview-movie" v-if="previewMovie">{{ previewMovie.title }}</p>
              </div>
            </div>
          </div>
          <div v-else class="placeholder-state">
            <svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>
            </svg>
            <p>Click Preview on a design to see it here</p>
          </div>
        </div>
      </div>
    </div><!-- /layout -->

    <!-- Movie search modal -->
    <div v-if="showMovieSearch" class="modal-overlay" @click="showMovieSearch = false">
      <div class="modal search-modal" @click.stop>
        <div class="modal-header">
          <h4>Select preview movie</h4>
          <button class="icon-btn" @click="showMovieSearch = false">×</button>
        </div>
        <div class="modal-body">
          <input aria-label="Search by title" type="text" v-model="movieSearchTerm" placeholder="Search by title…" autofocus />
          <div class="search-results">
            <button v-for="movie in movieSearchResults" :key="movie.key" class="search-result" @click="selectPreviewMovie(movie)">
              <span class="title">{{ movie.title }}</span>
            </button>
            <p v-if="!movieSearchResults.length" class="help small">No movies match.</p>
          </div>
        </div>
      </div>
    </div>


    <!-- Import presets (v1.9.124): a window from Import at the top, not a box at the bottom. -->
    <div v-if="showImportExport" class="modal-overlay" @click.self="showImportExport = false">
      <div class="modal import-modal" role="dialog" aria-label="Import designs">
        <div class="modal-header">
          <h4>Import designs</h4>
          <button class="icon-btn" aria-label="Close" @click="showImportExport = false">×</button>
        </div>
        <p class="help">Open an exported .json or .zip, or paste design JSON.</p>
        <textarea
          v-model="importText"
          placeholder="Paste design JSON here, or use Open file…"
          rows="8"
          class="import-box"
        ></textarea>
        <p v-if="importOverlayInfo" class="help overlay-info">{{ importOverlayInfo }}</p>
        <div class="actions" style="justify-content:flex-start;">
          <button class="primary" @click="handleImport" :disabled="importing || !importText.trim()">
            {{ importing ? 'Importing…' : 'Import JSON' }}
          </button>
          <button class="secondary" @click="importText = ''" :disabled="!importText.trim()">Clear</button>
          <button class="secondary" @click="presetFileInput?.click()" title="Load a design .json into the box, or import a shared .zip">Open file…</button>
          <input ref="presetFileInput" type="file" accept=".json,application/json,.zip,application/zip" style="display: none" @change="onPresetFile" />
        </div>
        <div class="import-defaults">
          <span class="help">Want Simposter's built-in starter designs (the ones offered during onboarding)?</span>
          <button class="secondary tiny" @click="handleImportDefaults" :disabled="importingDefaults">
            {{ importingDefaults ? 'Importing…' : 'Import Simposter defaults' }}
          </button>
        </div>
      </div>
    </div>
    <!-- Fallback rules modal -->
  </div>
  <ExportPresetsModal v-if="showExport" :presets="presets" :initial="[...selectedPresets]" @close="showExport = false" />
  <PresetShareModal v-if="shareTarget" :keys="shareTarget.keys" :title="shareTarget.title" @close="shareTarget = null" />
  <PresetRefreshPrompt v-if="refreshPrompt" :state="refreshPrompt" @close="closeRefreshPrompt" />
  <ThumbArtDesigner v-if="designerPresetId" :key="designerKind + designerPresetId" :kind="designerKind" :preset-id="designerPresetId" @close="designerPresetId = null" @saved="onDesignerSaved" />
</template>

<style scoped>
.thumb-new-row { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
.thumb-new-row > input, .thumb-new-row > select { flex: 1 1 200px; width: auto; min-width: 160px; }
.thumb-new-row > button { flex: 0 0 auto; }
.template-manager {
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-width: 0;
}
[data-theme='light'] .preset-card { background: var(--surface); }
[data-theme='light'] .preset-card .icon-btn { background: var(--surface); }
.used-by { font-size: var(--fs-caption); color: var(--text-secondary); overflow-wrap: anywhere; }
.pill {
  padding: 8px 14px;
  border-radius: 999px;
  background: rgba(61, 214, 183, 0.15);
  color: var(--accent, #3dd6b7);
  font-weight: 600;
  font-size: var(--fs-body);
}
.layout {
  display: grid;
  grid-template-columns: 1.4fr 0.6fr;
  gap: 20px;
  align-items: start;
}
@media (max-width: 1200px) {
  /* minmax(0, 1fr), not 1fr: a plain 1fr column grows to its widest child
     and pushed the page past the screen edge on phones */
  .layout { grid-template-columns: minmax(0, 1fr); }
}
.layout.single { grid-template-columns: minmax(0, 1fr); }
.column {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.section {
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 12px;
  padding: 20px;
  background: var(--surface, #161b28);
  display: flex;
  flex-direction: column;
  gap: 0;
}
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}
.section-header h3 { margin: 0; font-size: var(--fs-title); }

/* Collapsible section toggle */
.section-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  width: 100%;
  text-align: left;
  color: inherit;
  font-family: inherit;
  margin-bottom: 0;
}
.toggle-left { display: flex; flex-direction: column; gap: 2px; }
.toggle-left h3 { margin: 0; font-size: var(--fs-title); }
.defaults-body { display: flex; flex-direction: column; gap: 14px; margin-top: 16px; }

.acc-chevron { transition: transform 0.2s; flex-shrink: 0; color: var(--text-secondary); }
.acc-chevron.open { transform: rotate(180deg); }

.help {
  color: var(--text-secondary, #9aa4b5);
  font-size: var(--fs-body);
}
.help.small { display: block; font-size: var(--fs-small); margin-top: 4px; }
.help.overlay-info { display: block; margin: 6px 0 0; color: #3dd6b7; }

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
  align-items: flex-end;
}
.grid.preferences-grid { grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); }
.preferences-grid { align-items: start; }
.defaults-group { margin: 0 0 2px; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary, #e6e9ef); }
.defaults-group-help { display: block; margin: 0 0 8px !important; }
.grid.preferences-grid + .defaults-group { margin-top: 18px; }

.label-text { display: block; margin-bottom: 6px; color: var(--text-secondary, #9aa4b5); font-size: var(--fs-body); }

select, textarea, input {
  width: 100%;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--border, #2a2f3e);
  background: var(--input-bg, #111623);
  color: var(--text-primary, #fff);
  font-family: inherit;
  transition: border-color 0.2s, box-shadow 0.2s;
  box-sizing: border-box;
}
select:focus, textarea:focus, input:focus {
  outline: none;
  border-color: rgba(61, 214, 183, 0.5);
  box-shadow: 0 0 0 3px rgba(61, 214, 183, 0.1);
}

.primary, .secondary {
  padding: 10px 16px;
  border-radius: 8px;
  border: 1px solid var(--border, #2a2f3e);
  background: var(--surface, #1e2435);
  color: var(--text-primary, #fff);
  cursor: pointer;
  font-weight: 500;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  font-family: inherit;
}
.primary {
  background: #3dd6b7;
  border: none;
  color: #0a0f1a;
  font-weight: 600;
}
.primary:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(61, 214, 183, 0.3); }
.secondary:hover:not(:disabled) { background: var(--surface-hover, #252b3f); border-color: rgba(61, 214, 183, 0.3); }
.primary:disabled, .secondary:disabled { opacity: 0.5; cursor: not-allowed; }
.secondary.tiny { padding: 6px 12px; font-size: var(--fs-body); }

.actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }

.import-box {
  width: 100%;
  min-height: 140px;
  resize: vertical;
  font-family: var(--font-mono);
  font-size: var(--fs-body);
}
.loading { color: var(--text-secondary, #9aa4b5); padding: 20px; text-align: center; }

/* Presets list */
.presets-list { display: flex; flex-direction: column; gap: 16px; }
.template-block {
  display: flex;
  flex-direction: column;
  gap: 10px;
  scroll-margin-top: 64px;
}
.template-header {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.template-header .new-btn { margin-left: auto; }
.group-title { margin: 0; font-size: var(--fs-title, 1.1rem); color: var(--accent, #3dd6b7); border-radius: 6px; }
.group-help { margin: -4px 0 0; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b5); }
.group-empty { margin: 0; padding: 14px; border: 1px dashed var(--border, #2a2f3e); border-radius: 10px; text-align: center; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b5); }
.new-form { padding: 12px; border: 1px solid rgba(61, 214, 183, 0.3); border-radius: 10px; background: rgba(61, 214, 183, 0.05); display: flex; flex-direction: column; gap: 8px; }
.new-form-help { margin: 0; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b5); }
.in-preview { font-size: var(--fs-meta); font-weight: 600; color: var(--accent, #3dd6b7); padding: 2px 8px; border-radius: 999px; background: rgba(61, 214, 183, 0.12); white-space: nowrap; }

/* v1.9.124: Import and Export in the page header, and a jump bar to each template. */
.jump-bar {
  position: sticky; top: 0; z-index: 20;
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  padding: 8px 10px; margin: -6px 0;
  border: 1px solid var(--border, #2a2f3e); border-radius: 12px;
  background: color-mix(in srgb, var(--surface, #161b28) 92%, transparent);
  backdrop-filter: blur(6px);
}
.jump-chip {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 6px 12px; border-radius: 999px;
  border: 1px solid var(--border, #2a2f3e); background: transparent;
  color: var(--text-primary, #fff); font-size: var(--fs-small); cursor: pointer;
}
.jump-chip:hover { border-color: var(--accent, #3dd6b7); }
.jump-chip.on { border-color: var(--accent, #3dd6b7); background: rgba(61, 214, 183, 0.12); color: var(--accent, #3dd6b7); }
.jump-count { font-size: var(--fs-meta); padding: 0 6px; border-radius: 999px; background: rgba(255,255,255,0.08); color: var(--text-secondary, #9aa4b5); }
.jump-total { margin-left: auto; font-size: var(--fs-small); color: var(--text-secondary, #9aa4b5); }

/* Import window and the Preview on picker. */
.import-modal { width: 640px; }
.import-defaults { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding-top: 12px; border-top: 1px solid var(--border, #2a2f3e); }
.preview-on { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.preview-on label { font-size: var(--fs-small); color: var(--text-secondary, #9aa4b5); }
.preview-on select { width: auto; min-width: 170px; }
.template-header h4 { margin: 0; font-size: var(--fs-body); color: var(--accent, #3dd6b7); }
.count { color: var(--text-secondary, #9aa4b5); font-size: var(--fs-body); }

/* Preset cards — now full-width list items */
.preset-cards { display: flex; flex-direction: column; gap: 6px; }

.preset-card {
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 8px;
  background: rgba(0,0,0,0.15);
  transition: border-color 0.2s;
  overflow: hidden;
}
.preset-card:hover { border-color: rgba(61, 214, 183, 0.3); }
.preset-card.selected { border-color: rgba(61, 214, 183, 0.6); background: rgba(61, 214, 183, 0.04); }
.preset-card.expanded { border-color: rgba(91, 141, 238, 0.5); }

/* Card header row */
.preset-card-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  cursor: default;
}
.checkbox { display: flex; align-items: center; flex-shrink: 0; }
.checkbox input[type="checkbox"] { width: 16px; height: 16px; cursor: pointer; margin: 0; }

.preset-card-title {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  flex: 0 1 170px;
  overflow-wrap: anywhere;
}
.preset-name { max-width: 100%; font-weight: 600; font-size: var(--fs-body); line-height: 1.25; cursor: pointer; }
.rename-input {
  font-weight: 600;
  font-size: var(--fs-body);
  padding: 2px 6px;
  border-radius: 4px;
  border: 1px solid rgba(61, 214, 183, 0.5);
  background: var(--input-bg, #111623);
  color: var(--text-primary, #fff);
  width: 120px;
  box-shadow: 0 0 0 2px rgba(61, 214, 183, 0.15);
}

/* Chip summary row */
.preset-chips {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
  flex: 1;
  cursor: pointer;
}
.chip {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: var(--fs-caption);
  font-weight: 600;
  border: 1px solid transparent;
  white-space: nowrap;
}
.chip-default { background: rgba(255,255,255,0.06); border-color: rgba(255,255,255,0.1); color: #c0cce0; }
.chip-white { background: rgba(220,230,255,0.1); border-color: rgba(220,230,255,0.25); color: #dce6ff; }
.chip-accent { background: rgba(61,214,183,0.12); border-color: rgba(61,214,183,0.3); color: #3dd6b7; }
.chip-muted { background: rgba(150,160,180,0.1); border-color: rgba(150,160,180,0.2); color: #8090a8; }
.chip-warn { background: rgba(255,170,80,0.12); border-color: rgba(255,170,80,0.3); color: #ffaa50; cursor: help; }
.chip-season { background: rgba(139,92,246,0.12); border-color: rgba(139,92,246,0.3); color: #a78bfa; }
.chip-key { opacity: 0.55; font-weight: 500; margin-right: 4px; }
.chip-val { font-weight: 700; }

/* Action buttons */
.preset-actions { display: flex; gap: 4px; flex-shrink: 0; }
.icon-btn.design-btn { font-size: var(--fs-small); color: var(--accent, #3dd6b7); border-color: rgba(61, 214, 183, 0.35); }

.icon-btn {
  border: 1px solid var(--border, #2a2f3e);
  background: rgba(0,0,0,0.3);
  color: var(--text-secondary, #9aa4b5);
  border-radius: 6px;
  padding: 5px 8px;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s, opacity 0.15s, transform 0.15s, box-shadow 0.15s;
  font-size: var(--fs-body);
  line-height: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}
.icon-btn.tiny { padding: 3px 7px; font-size: var(--fs-small); }
.icon-btn:hover:not(:disabled) { background: rgba(255,255,255,0.1); color: var(--text-primary, #fff); }
.icon-btn.danger { border-color: rgba(255,107,107,0.4); color: #ff6b6b; }
.icon-btn.danger:hover:not(:disabled) { background: rgba(255,107,107,0.15); border-color: #ff6b6b; }
.icon-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.chevron { transition: transform 0.2s; }
.chevron.open { transform: rotate(180deg); }

/* Expanded card body */
.preset-card-body {
  border-top: 1px solid var(--border, #2a2f3e);
  padding: 12px 14px;
  background: rgba(0,0,0,0.1);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* Series/Season tabs */

/* Settings grid */


/* Preview panel */
.preview-panel { position: sticky; top: 24px; align-self: flex-start; gap: 16px; }
.preview-controls { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 4px; }
.selected-movie-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 10px;
  background: rgba(61,214,183,0.08);
  font-size: var(--fs-body);
}
.chip-label { font-size: var(--fs-meta); color: var(--text-secondary, #9aa4b5); text-transform: uppercase; letter-spacing: 0.04em; }
.chip-title { font-weight: 600; max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.preview-box {
  min-height: 380px;
  border: 2px dashed var(--border, #2a2f3e);
  border-radius: 12px;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: center;
  justify-content: center;
  background: rgba(0,0,0,0.2);
}
.preview-content { display: flex; flex-direction: column; gap: 12px; align-items: center; width: 100%; }
.preview-box img { max-width: 100%; max-height: 560px; border-radius: 8px; box-shadow: 0 12px 40px rgba(0,0,0,0.4); }
.preview-info { display: flex; flex-direction: column; gap: 8px; align-items: center; width: 100%; }
.preview-details { display: flex; flex-direction: column; gap: 4px; align-items: center; text-align: center; }
.preview-template { margin: 0; color: var(--accent, #3dd6b7); font-size: var(--fs-body); }
.preview-movie { margin: 0; color: var(--text-secondary, #9aa4b5); font-size: var(--fs-small); }

.placeholder-state { display: flex; flex-direction: column; align-items: center; gap: 12px; color: var(--text-secondary, #9aa4b5); opacity: 0.5; }
.placeholder-state p { margin: 0; font-size: var(--fs-body); }
.loading-state { display: flex; flex-direction: column; align-items: center; gap: 16px; color: var(--text-secondary); }
.loading-state p { margin: 0; }
.error-state { color: #ff6b6b; text-align: center; padding: 20px; }
.error-state p { margin: 0; }

.spinner {
  width: 36px; height: 36px;
  border: 3px solid rgba(61,214,183,0.2);
  border-top-color: #3dd6b7;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* Modals */
.modal-overlay {
  position: fixed; inset: 0;
  background: rgba(0,0,0,0.7);
  display: flex; align-items: center; justify-content: center;
  z-index: 999; padding: 1rem;
  backdrop-filter: blur(4px);
}
.modal {
  background: var(--surface, #161b28);
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 12px;
  padding: 24px;
  width: 560px;
  max-width: 95vw;
  display: flex; flex-direction: column; gap: 16px;
  box-shadow: 0 20px 60px rgba(0,0,0,0.5);
  max-height: 90vh;
  overflow-y: auto;
}
.modal.search-modal { width: 480px; }
.modal-header { display: flex; align-items: center; justify-content: space-between; }
.modal-header h4 { margin: 0; font-size: var(--fs-title); }

.search-results { display: flex; flex-direction: column; gap: 6px; margin-top: 12px; max-height: 300px; overflow: auto; }
.search-result {
  width: 100%; text-align: left; padding: 9px 12px;
  border: 1px solid var(--border, #2a2f3e);
  border-radius: 8px; background: rgba(255,255,255,0.03);
  color: var(--text-primary, #fff); cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
  font-family: inherit;
}
.search-result:hover { border-color: rgba(61,214,183,0.4); background: rgba(61,214,183,0.06); }
.search-result .title { font-weight: 600; display: block; font-size: var(--fs-body); }

@media (max-width: 900px) {
  .preset-chips { display: none; }
  .preset-card-title { width: auto; flex: 1; }
}

@media (max-width: 600px) {
  .template-manager { gap: 14px; }
  /* name on its own line; the action buttons used to squeeze it to zero width */
  .preset-card-header { flex-wrap: wrap; }
  .preset-card-title { flex: 1 1 calc(100% - 180px); min-width: 0; }
  .preset-actions { flex-wrap: wrap; }
  .pill { white-space: nowrap; padding: 6px 10px; font-size: var(--fs-small); }
  .section { padding: 14px; }
}
.preset-id-line { font-size: var(--fs-meta); color: var(--text-secondary); margin-bottom: 8px; }
.preset-id-line code { font-size: var(--fs-meta); }

/* v1.9.110: labelled row actions and the More menu. */
.act-btn { border: 1px solid var(--border, #2a2f3e); background: transparent; color: var(--text-primary, #fff); border-radius: 6px; padding: 6px 10px; font-size: var(--fs-small); line-height: 1; cursor: pointer; display: inline-flex; align-items: center; gap: 4px; }
.act-btn:hover:not(:disabled) { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); }
.act-btn.design-btn { color: var(--accent, #3dd6b7); border-color: rgba(61, 214, 183, 0.35); }
.act-btn.more-btn { padding: 5px 7px; }
.more-wrap { position: relative; }
.preset-card:has(.more-menu) { overflow: visible; z-index: 5; position: relative; }
.more-menu { position: absolute; right: 0; top: calc(100% + 4px); z-index: 30; min-width: 170px; padding: 5px; border-radius: 10px; background: var(--surface, #1e293b); border: 1px solid var(--border, #2a2f3e); box-shadow: 0 12px 30px rgba(0,0,0,0.5); display: flex; flex-direction: column; }
.more-menu button { padding: 8px 10px; border: 0; border-radius: 6px; background: none; color: var(--text-primary, #fff); font-size: var(--fs-small); text-align: left; cursor: pointer; }
.more-menu button:hover:not(:disabled) { background: rgba(255,255,255,0.06); }
.more-menu button.danger { color: #f87171; }
.more-menu button:disabled { opacity: 0.5; cursor: default; }
.more-sep { height: 1px; margin: 4px 0; background: var(--border, #2a2f3e); }
:root[data-theme='light'] .more-menu { background: #fff; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .pill { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .help.overlay-info { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .template-header h4 { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .group-title,
:root[data-theme='light'] .jump-chip.on,
:root[data-theme='light'] .in-preview { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .jump-count { background: rgba(0,0,0,0.06); }
:root[data-theme='light'] .jump-bar { background: color-mix(in srgb, #fff 92%, transparent); }
:root[data-theme='light'] .chip-default { color: var(--text-secondary); }
:root[data-theme='light'] .chip-white { color: var(--text-primary); }
:root[data-theme='light'] .chip-accent { color: color-mix(in srgb, #3dd6b7 55%, black); }
:root[data-theme='light'] .chip-muted { color: var(--text-secondary); }
:root[data-theme='light'] .chip-warn { color: color-mix(in srgb, #ffaa50 55%, black); }
:root[data-theme='light'] .chip-season { color: var(--text-secondary); }
:root[data-theme='light'] .icon-btn.danger { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .preview-template { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .error-state { color: color-mix(in srgb, #ff6b6b 55%, black); }
</style>
