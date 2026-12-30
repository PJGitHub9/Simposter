<script setup lang="ts">
import { useBottomBar } from '@/composables/useBottomBar'
// Thumb art designer (v1.9.78): edit a thumb art preset with a live 16:9
// preview, laid out like the poster editor. Left: the preview and the title,
// backdrop and logo it is drawn with. Right: the preset's settings (the same
// THUMB_FIELDS list Template Manager's type-in form uses), in tabs.
// Previews go through /api/preview with template "thumbart": the request's
// options override the saved preset's, so unsaved changes show at once.
// Save merges into the preset (/api/presets/save); "Save as new" makes another.
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { pickLogo } from '@/services/logoPick'
import { useRenderService } from '@/services/render'
import { useNotification } from '@/composables/useNotification'
import { candidateThumb } from '@/services/mediuxImage'
import { FIELD_GROUPS, changedFieldPayload, fieldsFor, isFieldVisible, prefillFor, toDisplay, type PresetField } from '@/services/presetFields'
import type { MovieInput, PresetOptions } from '@/services/types'
import PreviewOverlay, { type PreviewBox } from '@/components/editor/PreviewOverlay.vue'
import PresetOverlayList from '@/components/presets/PresetOverlayList.vue'
import PresetRefreshPrompt from '@/components/presets/PresetRefreshPrompt.vue'
import { usePresetRefreshPrompt } from '@/composables/usePresetRefreshPrompt'
import { presetOverlayLists, type OverlayLists } from '@/services/presetOverlayLists'
import { confirmDialog, promptDialog } from '@/composables/useConfirm'

type DesignItem = { key: string; title: string; year?: number | string | null; mediaType?: 'movie' | 'tv-show'; tmdb_id?: number | null }
type PresetRecord = { id: string; name?: string; options?: Record<string, unknown> }
type ImageSource = { url: string; thumb?: string; source?: string; has_text?: boolean }

// presetId: a thumb art preset id, or `poster::<id>` to open a poster preset fitted to 16:9.
// logoScale: logo box size for a poster preset (the Thumb Art editor's Logo Size, 1.5 by default).
// kind (v1.9.86): 'titlecard' designs title card presets: shows only, with a season
// and episode to preview, the episode's still as the background.
// sendTo + startEpisode (v1.9.88): opened from a show's Title cards section on
// one episode, the designer can send that one card as it looks now (saved or not).
export type CardSendTarget = { server_id: string; library_id: string; tmdb_id: number; tvdb_id?: number | null }
const props = defineProps<{
  presetId?: string | null; item?: DesignItem | null; logoScale?: number; kind?: 'thumbart' | 'titlecard' | 'backdrop'
  sendTo?: CardSendTarget | null; startEpisode?: [number, number] | null
}>()
const footEl = ref<HTMLElement | null>(null)
useBottomBar(footEl)
const emit = defineEmits<{ close: []; saved: [presetId: string]; sent: [season: number, episode: number] }>()
// v1.9.161: 'backdrop' designs backdrop presets: the same 16:9 canvas and overlays
// as thumb art, sent as the title's backdrop. Poster presets aren't offered.
const TPL = props.kind === 'titlecard' ? 'titlecard' : props.kind === 'backdrop' ? 'backdrop' : 'thumbart'
const isCard = TPL === 'titlecard'
const isBackdrop = TPL === 'backdrop'
const KIND_NAME = isCard ? 'title card' : isBackdrop ? 'backdrop' : 'thumb art'
const KIND_TITLE = isCard ? 'Title card' : isBackdrop ? 'Backdrop' : 'Thumb art'

const apiBase = getApiBase()
const { success, error: notifyError } = useNotification()
const render = useRenderService()

const fields = fieldsFor(TPL)

// ---- Presets ----
const presets = ref<PresetRecord[]>([])
// Poster presets open read-only (v1.9.79): shown fitted to 16:9, never saved
// back to the poster preset. Save as new keeps the changes as a thumb art preset.
const posterPresets = ref<PresetRecord[]>([])
const fitted = ref<Record<string, Record<string, unknown>>>({})
const POSTER = 'poster::'
const currentId = ref<string>('')
const isPoster = computed(() => currentId.value.startsWith(POSTER))
const current = computed<PresetRecord | null>(() => {
  if (!isPoster.value) return presets.value.find(p => p.id === currentId.value) || null
  const id = currentId.value.slice(POSTER.length)
  const p = posterPresets.value.find(x => x.id === id)
  return p ? { id: p.id, name: p.name, options: fitted.value[id] || {} } : null
})
async function ensureFitted(choice: string) {
  if (!choice.startsWith(POSTER)) return
  const id = choice.slice(POSTER.length)
  if (fitted.value[id]) return
  const scale = props.logoScale ?? 1.5
  const res = await fetch(`${apiBase}/api/presets/thumb-fit?template_id=uniformlogo&preset_id=${encodeURIComponent(id)}&logo_scale=${scale}`)
  if (!res.ok) throw new Error(`error ${res.status}`)
  fitted.value = { ...fitted.value, [id]: (await res.json()).options || {} }
}
const values = ref<Record<string, unknown>>({})
const loaded = ref<Record<string, unknown>>({}) // as loaded, so only changed fields are layered on
const baseline = ref('')
const saving = ref(false)

// Title card and thumb art overlays: the preset's overlay list, set on the
// Extras tab. They go on every card or thumb art made with the preset. A poster
// preset fitted to 16:9 has no list here (its overlays are poster ones).
const OVERLAY_SHAPE = isCard ? 'card' : 'thumb'
const hasOverlayList = computed(() => isCard || !isPoster.value)
const cardOverlays = ref<OverlayLists>({ ids: [], below: [] })
const overlayBaseline = ref('')
const cardConfigs = ref<{ id: string; name: string }[]>([])

function loadValues() {
  const o = current.value?.options || {}
  const v: Record<string, unknown> = {}
  for (const f of fields) v[f.key] = toDisplay(f, o[f.key])
  values.value = v
  loaded.value = { ...v }
  baseline.value = JSON.stringify(v)
  cardOverlays.value = hasOverlayList.value ? presetOverlayLists(o).series : { ids: [], below: [] }
  overlayBaseline.value = JSON.stringify(cardOverlays.value)
}
const overlaysDirty = computed(() => hasOverlayList.value && JSON.stringify(cardOverlays.value) !== overlayBaseline.value)
const dirty = computed(() => baseline.value !== '' && (JSON.stringify(values.value) !== baseline.value || overlaysDirty.value))

async function loadPresets(selectId?: string) {
  const res = await fetch(`${apiBase}/api/presets?include_thumb=1`)
  const data = await res.json()
  presets.value = data?.[TPL]?.presets || []
  posterPresets.value = isCard || isBackdrop ? [] : (data?.uniformlogo?.presets || [])
  const want = selectId || currentId.value || props.presetId || ''
  const exists = want.startsWith(POSTER)
    ? posterPresets.value.some(p => POSTER + p.id === want)
    : presets.value.some(p => p.id === want)
  const firstPoster = posterPresets.value[0] ? POSTER + posterPresets.value[0].id : ''
  const choice = exists ? want : (presets.value[0]?.id || firstPoster)
  await ensureFitted(choice)
  currentId.value = choice
  loadValues()
}

async function choosePreset(id: string, select?: HTMLSelectElement) {
  if (id === currentId.value) return
  if (dirty.value && !(await confirmDialog({
    title: 'Discard the unsaved changes to this design?',
    confirmLabel: 'Discard',
    danger: true,
  }))) {
    if (select) select.value = currentId.value
    return
  }
  try {
    await ensureFitted(id)
  } catch (e) {
    notifyError(`Couldn't open the design: ${e instanceof Error ? e.message : e}`)
    if (select) select.value = currentId.value
    return
  }
  currentId.value = id
  loadValues()
}

// The preset as saved, with only the fields changed here on top. Untouched
// fields are never written, so keys the preset doesn't have stay unset and the
// renderer keeps its own defaults for them.
const editedOptions = computed<Record<string, unknown>>(() => {
  const out: Record<string, unknown> = {
    ...(current.value?.options || {}),
    ...changedFieldPayload(fields, loaded.value, values.value),
    ...(overlaysDirty.value ? { overlay_config_ids: [...cardOverlays.value.ids], overlay_config_ids_below: [] } : {}),
  }
  // A poster preset's overlays are made for posters: thumb art never draws them,
  // so the preview leaves them off and Save as new doesn't copy them.
  if (isPoster.value) for (const k of ['overlay_config_ids', 'overlay_config_ids_below', 'overlay_config_id']) delete out[k]
  return out
})

// ---- Tabs and fields ----
// Title cards and thumb art always show Extras, for the overlay list.
const tabs = FIELD_GROUPS.filter(g => fields.some(f => f.group === g.id) || g.id === 'extras')
const tab = ref(tabs[0]?.id || 'image')
const shownValueOf = (key: string) => values.value[key]
const sections = computed(() => {
  const out: { title: string; fields: PresetField[] }[] = []
  for (const f of fields) {
    if (f.group !== tab.value || !isFieldVisible(f, shownValueOf)) continue
    const title = f.section || ''
    let sec = out.find(s => s.title === title)
    if (!sec) out.push((sec = { title, fields: [] }))
    sec.fields.push(f)
  }
  return out
})
const setValue = (f: PresetField, v: unknown) => { values.value = { ...values.value, ...prefillFor(f.key, v, values.value), [f.key]: v } }
// Sliders: percent fields show -100..100 unless the field says otherwise;
// pixel fields fall back to a range wide enough for the 2000x1125 canvas.
const sliderMin = (f: PresetField) => f.min ?? (f.type === 'percent' ? 0 : 0)
const sliderMax = (f: PresetField) => f.max ?? (f.type === 'percent' ? 100 : 2000)
const sliderStep = (f: PresetField) => f.step ?? (f.type === 'percent' ? 0.5 : 1)
const sliderValue = (f: PresetField) => {
  const v = values.value[f.key]
  if (v === '' || v == null) {
    const d = f.default != null ? Number(f.default) : NaN
    return Number.isNaN(d) ? sliderMin(f) : d
  }
  return Number(v)
}

// ---- Title, backdrop, logo ----
const item = ref<DesignItem | null>(props.item || null)
const titleQuery = ref('')
const titleKind = ref<'movie' | 'tv-show'>(isCard || props.item?.mediaType === 'tv-show' ? 'tv-show' : 'movie')
const movieList = ref<DesignItem[]>([])
const showList = ref<DesignItem[]>([])
const pickerOpen = ref(false)
const titleSource = computed(() => (titleKind.value === 'tv-show' ? showList.value : movieList.value))
const titleMatches = computed(() => {
  const q = titleQuery.value.trim().toLowerCase()
  const list = q ? titleSource.value.filter(t => t.title.toLowerCase().includes(q)) : titleSource.value
  return list.slice(0, 40)
})

async function loadTitles() {
  const get = async (url: string, kind: 'movie' | 'tv-show') => {
    try {
      const res = await fetch(`${apiBase}${url}`)
      const data = await res.json()
      return (Array.isArray(data) ? data : []).map((d: any) => ({ key: String(d.key), title: d.title, year: d.year, mediaType: kind }))
    } catch { return [] }
  }
  const [m, s] = await Promise.all([get('/api/movies?deduplicate=true', 'movie'), get('/api/tv-shows', 'tv-show')])
  movieList.value = m
  showList.value = s
  if (!item.value) {
    const first = isCard ? s[0] : (m[0] || s[0])
    if (first) pickTitle(first)
  }
}

function pickTitle(t: DesignItem) {
  item.value = t
  titleKind.value = t.mediaType === 'tv-show' ? 'tv-show' : 'movie'
  pickerOpen.value = false
  titleQuery.value = ''
  loadImages()
}
function randomTitle() {
  const list = titleSource.value
  const t = list[Math.floor(Math.random() * list.length)]
  if (t) pickTitle(t)
}

const backdrops = ref<ImageSource[]>([])
const logos = ref<ImageSource[]>([])
const backdropUrl = ref<string | null>(null)
const logoUrl = ref<string | null>(null)
const imagesLoading = ref(false)
const imagesError = ref<string | null>(null)
// v1.9.135: says where the images came from when it isn't TMDb.
const imagesNote = ref<string | null>(null)
// The title's backdrop and logo on its media server, from Simposter's cache
// (fetched from the server the first time). Null for a piece the server lacks.
async function serverImages(key: string, tv: boolean): Promise<{ backdrop: string | null; logo: string | null }> {
  const one = async (kind: 'backdrop' | 'logo') => {
    for (const extra of ['', '&force_refresh=1']) {
      try {
        const r = await fetch(`${apiBase}/api/${kind}/${encodeURIComponent(key)}?meta=1&is_tv=${tv ? 1 : 0}${extra}`)
        if (r.ok) {
          const url = (await r.json())?.url
          if (url) return String(url)
        }
      } catch { /* try the next way */ }
    }
    return null
  }
  const [backdrop, logo] = await Promise.all([one('backdrop'), one('logo')])
  return { backdrop, logo }
}
let imagesSeq = 0
// pr-116 edits: start on the logo the preset's logo choice picks (White logo
// and so on), as batch thumb art and title cards do, and pick again when the
// choice changes. A logo clicked by hand stays until then.
const logoTmdb = ref<{ id: number; tv: boolean } | null>(null)
async function repickLogo(seq = imagesSeq) {
  const t = logoTmdb.value
  if (!t || !logos.value.length) return
  const url = await pickLogo(t.id, t.tv, editedOptions.value)
  if (seq !== imagesSeq || url === undefined) return
  logoUrl.value = url && logos.value.some(l => l.url === url) ? url : (url === null ? null : logoUrl.value)
}
watch(() => [editedOptions.value.logo_mode, editedOptions.value.logo_preference], () => { void repickLogo() })

async function loadImages() {
  const it = item.value
  if (!it) return
  const seq = ++imagesSeq
  imagesLoading.value = true
  imagesError.value = null
  backdrops.value = []
  logos.value = []
  backdropUrl.value = null
  logoUrl.value = null
  const tv = it.mediaType === 'tv-show'
  imagesNote.value = null
  try {
    let tmdbId = it.tmdb_id || null
    if (!tmdbId) {
      const r = await fetch(`${apiBase}/api/${tv ? 'tv-show' : 'movie'}/${encodeURIComponent(it.key)}/tmdb`)
      if (r.ok) tmdbId = (await r.json())?.tmdb_id || null
    }
    if (seq !== imagesSeq) return
    // v1.9.135: with no TMDb key (or no TMDb match, or TMDb down), use the
    // backdrop and logo your media server has, so Jellyfin/Plex-only setups work.
    let tmdbProblem = ''
    let data: { backdrops?: ImageSource[]; logos?: ImageSource[] } = {}
    if (!tmdbId) tmdbProblem = 'no TMDb match'
    else {
      const r = await fetch(`${apiBase}/api/tmdb/${tv ? 'tv/' : ''}${tmdbId}/images`)
      if (r.ok) data = await r.json()
      else {
        const detail = String((await r.json().catch(() => ({})))?.detail || '')
        tmdbProblem = /API_KEY not set/i.test(detail) ? 'no TMDb API key' : `TMDb error ${r.status}`
      }
    }
    if (seq !== imagesSeq) return
    if (tmdbProblem || !(data.backdrops || []).length) {
      const own = await serverImages(it.key, tv)
      if (seq !== imagesSeq) return
      if (own.backdrop) {
        backdrops.value = [{ url: own.backdrop, source: 'server', has_text: false }, ...(data.backdrops || [])]
        logos.value = own.logo ? [{ url: own.logo, source: 'server' }, ...(data.logos || [])] : (data.logos || [])
        backdropUrl.value = own.backdrop
        logoUrl.value = own.logo || logos.value[0]?.url || null
        imagesNote.value = tmdbProblem
          ? `Using your media server's backdrop${own.logo ? ' and logo' : ''} (${tmdbProblem}).${isCard ? ' Episode images need TMDb.' : ''}`
          : `TMDb has no backdrops for this title, so this is your media server's.`
        if (tmdbProblem) return
        logoTmdb.value = tmdbId ? { id: tmdbId, tv } : null
        if (isCard && tmdbId) {
          await loadSeasons(tmdbId, seq)
          if (seq === imagesSeq && episodeStill.value) backdropUrl.value = episodeStill.value
        }
        return
      }
      if (tmdbProblem) {
        imagesError.value = tmdbProblem === 'no TMDb API key'
          ? 'No TMDb API key is set and your media server has no backdrop for this title. Pick another title, or add a TMDb key in Settings → Artwork sources.'
          : `Couldn't load images (${tmdbProblem}), and your media server has no backdrop for this title. Pick another one.`
        return
      }
    }
    if (!tmdbId) return
    backdrops.value = data.backdrops || []
    logos.value = data.logos || []
    if (isCard) await loadSeasons(tmdbId, seq)
    // Same default as Batch Edit: the first textless backdrop, then the first logo.
    backdropUrl.value = (episodeStill.value ? episodeStill.value : (backdrops.value.find(b => b.has_text === false) || backdrops.value[0])?.url) || null
    logoUrl.value = logos.value[0]?.url || null
    logoTmdb.value = { id: tmdbId, tv }
    void repickLogo(seq)
    if (!backdropUrl.value) imagesError.value = 'This title has no backdrops. Pick another one.'
  } catch (e) {
    if (seq === imagesSeq) imagesError.value = e instanceof Error ? e.message : 'Couldn’t load images.'
  } finally {
    if (seq === imagesSeq) imagesLoading.value = false
  }
}

// ---- Title cards: season and episode (v1.9.86) ----
type CardEpisode = { episode: number; name: string; still: string | null }
const cardTmdb = ref<number | null>(null)
const seasons = ref<{ season: number; name: string }[]>([])
const cardSeason = ref<number | null>(null)
const cardEpisodes = ref<CardEpisode[]>([])
const cardEpisode = ref<number | null>(null)
const currentEpisode = computed(() => cardEpisodes.value.find(e => e.episode === cardEpisode.value) || null)
const episodeStill = computed(() => currentEpisode.value?.still || null)
async function loadSeasons(tmdbId: number, seq: number) {
  cardTmdb.value = tmdbId
  seasons.value = []
  cardEpisodes.value = []
  try {
    const r = await fetch(`${apiBase}/api/title-cards/seasons?tmdb_id=${tmdbId}`)
    const d = r.ok ? await r.json() : {}
    if (seq !== imagesSeq) return
    seasons.value = d.seasons || []
    const want = props.startEpisode && seasons.value.find(s => s.season === props.startEpisode![0])
    const first = want || seasons.value.find(s => s.season > 0) || seasons.value[0]
    cardSeason.value = first ? first.season : null
    if (first) await loadEpisodes(first.season)
  } catch { /* the preview falls back to a backdrop */ }
}
let episodesSeq = 0
async function loadEpisodes(season: number) {
  if (!cardTmdb.value) return
  cardSeason.value = season
  // Clicking seasons quickly starts several requests; only the newest may fill the list.
  const seq = ++episodesSeq
  let episodes: typeof cardEpisodes.value = []
  try {
    const r = await fetch(`${apiBase}/api/title-cards/episodes?tmdb_id=${cardTmdb.value}&season=${season}`)
    const d = r.ok ? await r.json() : {}
    episodes = d.episodes || []
  } catch { episodes = [] }
  if (seq !== episodesSeq) return
  cardEpisodes.value = episodes
  const want = props.startEpisode && props.startEpisode[0] === season
    && cardEpisodes.value.find(e => e.episode === props.startEpisode![1])
  pickEpisode(want ? want.episode : (cardEpisodes.value[0]?.episode ?? null))
}

// ---- Send this one card (v1.9.88) ----
const sending = ref(false)
const canSend = computed(() => isCard && !!props.sendTo && cardSeason.value !== null && cardEpisode.value !== null && !!backdropUrl.value)
async function sendOne() {
  const t = props.sendTo
  if (!t || cardSeason.value === null || cardEpisode.value === null || !backdropUrl.value) return
  const code = episodeVars.value.episode_code
  // The card as previewed when Send was pressed.
  const season = cardSeason.value
  const episode = cardEpisode.value
  const body = JSON.stringify({
    ...t, season, episode,
    options: editedOptions.value, background_url: backdropUrl.value, logo_url: logoUrl.value,
    preset_id: isPoster.value ? '' : currentId.value, episode_title: currentEpisode.value?.name || '',
  })
  const ok = await confirmDialog({
    title: `Send this title card to ${code}?`,
    message: `It goes to every server that has the show. A MediUX title card followed for ${code} stops being followed.`,
    confirmLabel: 'Send',
    danger: true,
  })
  if (!ok) return
  sending.value = true
  try {
    const res = await fetch(`${apiBase}/api/title-cards/send-one`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body,
    })
    const d = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(typeof d?.detail === 'string' ? d.detail : `error ${res.status}`)
    success(`Sent the ${code} title card${d.errors?.length ? ` (problems: ${d.errors.join('; ')})` : ''}.`)
    emit('sent', season, episode)
  } catch (e) {
    notifyError(`Couldn't send: ${e instanceof Error ? e.message : e}`)
  } finally {
    sending.value = false
  }
}
function pickEpisode(n: number | null) {
  cardEpisode.value = n
  const still = episodeStill.value
  if (still) backdropUrl.value = still
}
// The episode's values for the preview's text; never saved into the preset.
const episodeVars = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  if (!isCard) return out
  const s = cardSeason.value ?? 1
  const e = currentEpisode.value
  const n = e?.episode ?? 1
  return {
    episode_title: e?.name || `Episode ${n}`,
    episode_number: String(n),
    episode_code: `S${String(s).padStart(2, '0')}E${String(n).padStart(2, '0')}`,
    season_number: String(s),
    season_text: s === 0 ? 'Specials' : `Season ${s}`,
    season_name: seasons.value.find(x => x.season === s)?.name || '',
  }
})

// ---- Live preview ----
const previewImage = ref<string | null>(null)
const previewLoading = ref(false)
const previewError = ref<string | null>(null)
let previewSeq = 0
let previewTimer: ReturnType<typeof setTimeout> | null = null

async function doPreview() {
  if (!item.value || !backdropUrl.value || !currentId.value) return
  const seq = ++previewSeq
  previewLoading.value = true
  const movie: MovieInput = { key: item.value.key, title: item.value.title, year: item.value.year ?? undefined, mediaType: item.value.mediaType || 'movie' }
  const opts: Record<string, unknown> = { ...editedOptions.value, ...episodeVars.value }
  if (isCard) {
    // The picked show's key is its TMDb id, not a server key: send it as tmdb_id
    // so the preview looks the episode up (and its overlays' data) by TMDb id.
    const tmdb = item.value.tmdb_id || cardTmdb.value
    if (tmdb) Object.assign(movie, { apiMode: true, tmdb_id: tmdb })
    if (props.sendTo?.server_id) opts.card_server_id = props.sendTo.server_id
  }
  const data = await render.preview(movie, backdropUrl.value, logoUrl.value, opts as PresetOptions, TPL, isPoster.value ? undefined : currentId.value, false, true)
  if (seq !== previewSeq) return
  previewLoading.value = false
  if (data?.image_base64) {
    previewImage.value = `data:image/jpeg;base64,${data.image_base64}`
    previewError.value = null
  } else {
    previewError.value = render.error.value || 'Preview failed.'
  }
}
function schedulePreview() {
  if (previewTimer) clearTimeout(previewTimer)
  previewTimer = setTimeout(doPreview, 350)
}
watch([editedOptions, backdropUrl, logoUrl, currentId, episodeVars], schedulePreview, { deep: true })

// ---- Save ----
async function savePreset(id: string, name: string): Promise<boolean> {
  const res = await fetch(`${apiBase}/api/presets/save`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ template_id: TPL, preset_id: id, name, options: editedOptions.value }),
  })
  if (!res.ok) {
    const d = await res.json().catch(() => ({}))
    throw new Error(typeof d?.detail === 'string' ? d.detail : `error ${res.status}`)
  }
  return true
}

async function save() {
  if (!current.value || saving.value || isPoster.value) return
  saving.value = true
  try {
    const name = current.value.name || current.value.id
    const id = current.value.id
    const before = presetOverlayLists(current.value.options || {})
    const after = presetOverlayLists(editedOptions.value)
    await savePreset(id, name)
    await loadPresets(id)
    success(`Saved "${name}"`)
    emit('saved', currentId.value)
    // v1.9.137: thumb art presets' overlays are drawn on the server's thumb art too
    await offerRefresh(TPL, id, name, before, after)
  } catch (e) {
    notifyError(`Couldn't save: ${e instanceof Error ? e.message : e}`)
  } finally {
    saving.value = false
  }
}

const slugify = (s: string) => s.trim().replace(/\s+/g, '-').replace(/[^a-zA-Z0-9_-]/g, '').toLowerCase() || (isCard ? 'title-card' : isBackdrop ? 'backdrop' : 'thumb')

async function saveAsNew() {
  if (saving.value) return
  const base = current.value?.name || current.value?.id || KIND_TITLE
  const name = await promptDialog({
    title: `Save as a new ${KIND_NAME} design`,
    label: `Name for the new ${KIND_NAME} design`,
    value: isPoster.value ? `${base} thumb` : `${base} copy`,
    confirmLabel: 'Save',
  })
  if (!name) return
  const taken = new Set(presets.value.map(p => p.id))
  const root = slugify(name)
  let id = root
  for (let n = 2; taken.has(id); n++) id = `${root}-${n}`
  saving.value = true
  try {
    await savePreset(id, name)
    await loadPresets(id)
    success(`Created ${KIND_NAME} design "${name}"`)
    emit('saved', id)
  } catch (e) {
    notifyError(`Couldn't save: ${e instanceof Error ? e.message : e}`)
  } finally {
    saving.value = false
  }
}

function resetEdits() { loadValues() }

async function close() {
  if (dirty.value && !(await confirmDialog({
    title: 'Close without saving your changes?',
    confirmLabel: 'Close',
    danger: true,
  }))) return
  emit('close')
}
const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }

// ---- Fonts ----
const fonts = ref<string[]>([])
const { prompt: refreshPrompt, offer: offerRefresh, close: closeRefreshPrompt } = usePresetRefreshPrompt()

async function loadCardConfigs() {
  try {
    const d = await fetch(`${apiBase}/api/overlay-configs`).then(r => r.json())
    cardConfigs.value = (d?.configs || [])
      .filter((c: any) => c.shape === OVERLAY_SHAPE)
      .map((c: any) => ({ id: String(c.id), name: String(c.name || c.id) }))
  } catch {
    cardConfigs.value = []
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  try {
    const [, fo] = await Promise.all([loadPresets(), fetch(`${apiBase}/api/fonts`).then(r => r.json()).catch(() => ({}))])
    fonts.value = fo?.fonts || []
  } catch (e) {
    notifyError(`Couldn't load designs: ${e instanceof Error ? e.message : e}`)
  }
  if (item.value) loadImages()
  loadTitles()
  loadCardConfigs()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  if (previewTimer) clearTimeout(previewTimer)
})

const thumbSrc = (i: ImageSource) => candidateThumb(i as any)
// ---- Boxes on the preview (v1.9.79): the poster editor's PreviewOverlay ----
// Drag a box to move it, drag its corner to resize; the sliders follow, and the
// sliders move the boxes. Values are canvas pixels (2000x1125) and percent of
// the canvas, the same units the renderer uses.
const previewImgRef = ref<HTMLImageElement | null>(null)
const showBoxes = ref(true)
const num = (k: string, d: number) => {
  const v = Number(editedOptions.value[k])
  return editedOptions.value[k] == null || editedOptions.value[k] === '' || Number.isNaN(v) ? d : v
}
// Defaults match rendering.py / templates/universal.py.
const logoBox = computed<PreviewBox | null>(() => {
  if (String(editedOptions.value.logo_mode || '') === 'none') return null
  return {
    maxW: num('uniform_logo_max_w', 600),
    maxH: num('uniform_logo_max_h', 240),
    offsetX: Math.round(num('uniform_logo_offset_x', 0.5) * 1000) / 10,
    offsetY: Math.round(num('uniform_logo_offset_y', 0.78) * 1000) / 10,
  }
})
const textBox = computed<PreviewBox | null>(() => {
  const o = editedOptions.value
  if (!o.text_overlay_enabled) return null
  const hasBox = ['max_w', 'max_h', 'offset_x', 'offset_y', 'h_align', 'v_align'].some(n => o[`text_box_${n}`] != null)
  if (!hasBox && !o.text_bbox_enabled) {
    // Old layout without a text box: full-width text at position_y (as the renderer does).
    return { maxW: 1800, maxH: 1125, offsetX: 50, offsetY: Math.round(num('position_y', 0.75) * 100) }
  }
  // A missing text_box_* value falls back to the logo box, as in the renderer.
  const pick = (n: string, d: number) => o[`text_box_${n}`] != null ? num(`text_box_${n}`, d) : num(`uniform_logo_${n}`, d)
  return {
    maxW: pick('max_w', 600),
    maxH: pick('max_h', 240),
    offsetX: Math.round(pick('offset_x', 0.5) * 1000) / 10,
    offsetY: Math.round(pick('offset_y', 0.78) * 1000) / 10,
  }
})
// The second text box (v1.9.169, title cards): its own box, defaults as in
// templates/universal.py TEXT2_DEFAULTS.
const textBox2 = computed<PreviewBox | null>(() => {
  const o = editedOptions.value
  if (!isCard || !o.text_overlay_enabled || !o.text2_enabled) return null
  return {
    maxW: num('text2_box_max_w', 1500),
    maxH: num('text2_box_max_h', 100),
    offsetX: Math.round(num('text2_box_offset_x', 0.5) * 1000) / 10,
    offsetY: Math.round(num('text2_box_offset_y', 0.7) * 1000) / 10,
  }
})
// Percent fields are held as shown (0-100), so the box's percents go in as they are.
function setBox(prefix: 'uniform_logo' | 'text_box' | 'text2_box', b: PreviewBox) {
  values.value = {
    ...values.value,
    [`${prefix}_max_w`]: b.maxW,
    [`${prefix}_max_h`]: b.maxH,
    [`${prefix}_offset_x`]: b.offsetX,
    [`${prefix}_offset_y`]: b.offsetY,
  }
}

defineExpose({ dirty })
</script>

<template>
  <div class="tad-overlay" @click.self="close">
    <div class="tad" role="dialog" :aria-label="`${KIND_TITLE} designer`">
      <header class="tad-head">
        <h2>{{ KIND_TITLE }} designer</h2>
        <select class="tad-preset" :value="currentId" :aria-label="`${KIND_TITLE} design`" @change="choosePreset(($event.target as HTMLSelectElement).value, $event.target as HTMLSelectElement)">
          <optgroup v-if="presets.length" :label="`${KIND_TITLE} designs`">
            <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          </optgroup>
          <optgroup v-if="posterPresets.length" label="Poster designs, fitted to 16:9 (Save as new only)">
            <option v-for="p in posterPresets" :key="'poster-' + p.id" :value="POSTER + p.id">{{ p.name || p.id }}</option>
          </optgroup>
        </select>
        <span v-if="isPoster" class="tad-readonly">Poster design: changes can only be kept with Save as new</span>
        <span v-if="dirty" class="tad-dirty">Unsaved changes</span>
        <button type="button" class="tad-x" title="Close" @click="close">×</button>
      </header>

      <div v-if="!presets.length && !posterPresets.length" class="tad-empty">
        <template v-if="isCard || isBackdrop">No {{ KIND_NAME }} designs yet. Create one in Designs first.</template>
        <template v-else>No thumb art designs yet. Create one in Designs or the Thumb Art editor first.</template>
      </div>

      <div v-else class="tad-body">
        <section class="tad-left">
          <div class="tad-preview">
            <img v-if="previewImage" ref="previewImgRef" :src="previewImage" :alt="`${KIND_TITLE} preview`" />
            <PreviewOverlay
              v-if="previewImage"
              v-model:show-boxes="showBoxes"
              :img="previewImgRef"
              :can-show-boxes="true"
              :logo-box="logoBox"
              :text-box="textBox"
              :text-box2="textBox2"
              @update:logo-box="(b: PreviewBox) => setBox('uniform_logo', b)"
              @update:text-box="(b: PreviewBox) => setBox('text_box', b)"
              @update:text-box2="(b: PreviewBox) => setBox('text2_box', b)"
            />
            <div v-else class="tad-preview-empty">{{ imagesError || (imagesLoading ? 'Loading images…' : 'Pick a title to preview') }}</div>
            <div v-if="previewLoading" class="tad-spinner">Rendering…</div>
          </div>
          <p v-if="previewError" class="tad-error">{{ previewError }}</p>
          <p v-else-if="imagesNote" class="tad-note">{{ imagesNote }}</p>

          <div class="tad-title-row">
            <div v-if="!isCard" class="tad-kind" role="tablist">
              <button type="button" :class="{ active: titleKind === 'movie' }" @click="titleKind = 'movie'">Movies</button>
              <button type="button" :class="{ active: titleKind === 'tv-show' }" @click="titleKind = 'tv-show'">Shows</button>
            </div>
            <div class="tad-search">
              <input
                v-model="titleQuery"
                type="text"
                :placeholder="item ? `Preview title: ${item.title}${item.year ? ` (${item.year})` : ''}` : 'Search a title'"
                aria-label="Preview title"
                @focus="pickerOpen = true"
                @input="pickerOpen = true"
              />
              <ul v-if="pickerOpen && titleMatches.length" class="tad-matches">
                <li v-for="t in titleMatches" :key="t.mediaType + t.key">
                  <button type="button" @mousedown.prevent="pickTitle(t)">{{ t.title }}<span v-if="t.year"> ({{ t.year }})</span></button>
                </li>
              </ul>
            </div>
            <button type="button" class="tad-btn" title="Preview with a random title" @click="randomTitle">Random</button>
          </div>

          <div v-if="isCard && seasons.length" class="tad-episode-row">
            <label>
              <span class="tad-strip-label">Season</span>
              <select :value="cardSeason ?? ''" @change="loadEpisodes(Number(($event.target as HTMLSelectElement).value))">
                <option v-for="s in seasons" :key="s.season" :value="s.season">{{ s.name }}</option>
              </select>
            </label>
            <label>
              <span class="tad-strip-label">Episode</span>
              <select :value="cardEpisode ?? ''" @change="pickEpisode(Number(($event.target as HTMLSelectElement).value))">
                <option v-for="e in cardEpisodes" :key="e.episode" :value="e.episode">{{ e.episode }}. {{ e.name }}</option>
              </select>
            </label>
          </div>
          <div v-if="backdrops.length || episodeStill" class="tad-strip-block">
            <span class="tad-strip-label">{{ isCard ? 'Background (the episode still first)' : 'Backdrop' }}</span>
            <div class="tad-strip">
              <button v-if="episodeStill" type="button" class="tad-thumb wide" :class="{ active: episodeStill === backdropUrl }" @click="backdropUrl = episodeStill">
                <img :src="episodeStill.replace('/original/', '/w300/')" loading="lazy" alt="" />
                <span class="tad-tag">still</span>
              </button>
              <button v-for="b in backdrops.slice(0, 30)" :key="b.url" type="button" class="tad-thumb wide" :class="{ active: b.url === backdropUrl }" @click="backdropUrl = b.url">
                <img :src="thumbSrc(b)" loading="lazy" alt="" />
                <span v-if="b.has_text === false" class="tad-tag">textless</span>
              </button>
            </div>
          </div>
          <div class="tad-strip-block">
            <span class="tad-strip-label">Logo</span>
            <div class="tad-strip">
              <button type="button" class="tad-thumb logo none" :class="{ active: !logoUrl }" @click="logoUrl = null">None</button>
              <button v-for="l in logos.slice(0, 30)" :key="l.url" type="button" class="tad-thumb logo" :class="{ active: l.url === logoUrl }" @click="logoUrl = l.url">
                <img :src="thumbSrc(l)" loading="lazy" alt="" />
              </button>
            </div>
          </div>
          <p v-if="isCard && sendTo" class="tad-note">Send to {{ episodeVars.episode_code }} sends this card as it looks now, with this background and logo. Making a season with the design gives each episode its own still and the show's logo.</p>
          <p v-else-if="isCard" class="tad-note">The show, episode, background and logo are only for the preview. Each episode gets its own still and the show's logo when the cards are made.</p>
          <p v-else class="tad-note">The title, backdrop and logo are only for the preview. Batch Edit and the Thumb Art editor pick them per title.</p>
        </section>

        <section class="tad-right">
          <div class="tad-tabs" role="tablist">
            <button v-for="g in tabs" :key="g.id" type="button" :class="{ active: tab === g.id }" @click="tab = g.id">
              {{ g.id === 'image' ? (isCard ? 'Still' : 'Backdrop') : g.label }}
            </button>
          </div>
          <div class="tad-sections">
            <section v-if="tab === 'extras' && hasOverlayList" class="tad-section">
              <h5>Overlays</h5>
              <PresetOverlayList v-model="cardOverlays" :configs="cardConfigs" no-below />
              <p v-if="!cardConfigs.length" class="tad-help">No {{ isBackdrop ? 'thumb art' : KIND_NAME }} overlays yet. Make one in Overlays, under {{ isCard ? 'Title card overlays' : 'Thumb art overlays' }}{{ isBackdrop ? ' (they fit backdrops too)' : '' }}.</p>
              <p class="tad-help">These go on every {{ isCard ? 'card' : KIND_NAME }} made with this design, on top of the design, with each title's own values. Save the design to keep them.</p>
            </section>
            <section v-else-if="tab === 'extras'" class="tad-section">
              <h5>Overlays</h5>
              <p class="tad-help">Poster designs carry poster overlays, which thumb art doesn't use. Save as new to make a thumb art design, then pick thumb art overlays here.</p>
            </section>
            <section v-for="sec in sections" :key="sec.title" class="tad-section">
              <h5 v-if="sec.title">{{ sec.title }}</h5>
              <label v-for="f in sec.fields" :key="f.key" class="tad-field" :class="{ bool: f.type === 'bool' }">
                <span class="tad-label">{{ f.label }}</span>
                <input v-if="f.type === 'bool'" type="checkbox" :checked="!!values[f.key]" @change="setValue(f, ($event.target as HTMLInputElement).checked)" />
                <select v-else-if="f.type === 'select'" :value="values[f.key] ?? f.default ?? ''" @change="setValue(f, ($event.target as HTMLSelectElement).value)">
                  <option v-for="o in f.options" :key="o.value" :value="o.value">{{ o.label }}</option>
                </select>
                <span v-else-if="f.type === 'color'" class="tad-color">
                  <input type="color" :value="String(values[f.key] || '#ffffff').slice(0, 7)" @input="setValue(f, ($event.target as HTMLInputElement).value)" />
                  <input type="text" :value="values[f.key]" @change="setValue(f, ($event.target as HTMLInputElement).value)" />
                </span>
                <template v-else-if="f.type === 'font'">
                  <select v-if="fonts.length" :value="values[f.key] ?? ''" @change="setValue(f, ($event.target as HTMLSelectElement).value)">
                    <option v-if="f.key === 'text2_font_family'" value="">Same as main text</option>
                    <option v-if="values[f.key] && !fonts.includes(String(values[f.key]))" :value="values[f.key]">{{ values[f.key] }}</option>
                    <option v-for="name in fonts" :key="name" :value="name">{{ name }}</option>
                  </select>
                  <input v-else type="text" :value="values[f.key]" @change="setValue(f, ($event.target as HTMLInputElement).value)" />
                </template>
                <span v-else-if="f.type === 'number' || f.type === 'percent'" class="tad-slider">
                  <input
                    type="range"
                    :min="sliderMin(f)"
                    :max="sliderMax(f)"
                    :step="sliderStep(f)"
                    :value="sliderValue(f)"
                    @input="setValue(f, ($event.target as HTMLInputElement).value)"
                  />
                  <input
                    type="number"
                    :min="f.min"
                    :max="f.max"
                    :step="sliderStep(f)"
                    :value="values[f.key] ?? sliderValue(f)"
                    :placeholder="String(sliderValue(f))"
                    @input="setValue(f, ($event.target as HTMLInputElement).value)"
                  />
                </span>
                <textarea v-else-if="f.key === 'custom_text' || f.key === 'text2_custom_text'" rows="2" :value="String(values[f.key] ?? '')" @input="setValue(f, ($event.target as HTMLTextAreaElement).value)" />
                <input v-else type="text" :value="values[f.key]" @change="setValue(f, ($event.target as HTMLInputElement).value)" />
                <span v-if="f.help" class="tad-help">{{ f.help }}</span>
              </label>
            </section>
          </div>
          <footer ref="footEl" class="tad-foot">
            <button v-if="isCard && sendTo" type="button" class="tad-btn tad-send" :disabled="!canSend || sending || saving" @click="sendOne"
              title="Sends this card as it looks now. Saving the design isn't needed.">
              {{ sending ? 'Sending…' : `Send to ${episodeVars.episode_code}` }}
            </button>
            <button type="button" class="tad-btn" :disabled="!dirty || saving" @click="resetEdits">Undo changes</button>
            <button type="button" class="tad-btn" :disabled="saving || !current" @click="saveAsNew">Save as new</button>
            <button
              type="button"
              class="tad-btn primary"
              :disabled="!dirty || saving || isPoster"
              :title="isPoster ? 'Poster designs can’t be changed here. Use Save as new to keep your changes as a thumb art design.' : ''"
              @click="save"
            >{{ saving ? 'Saving…' : 'Save' }}</button>
          </footer>
        </section>
      </div>
    </div>
    <PresetRefreshPrompt v-if="refreshPrompt" :state="refreshPrompt" @close="closeRefreshPrompt" />
  </div>
</template>

<style scoped>
.tad-episode-row { display: flex; gap: 12px; flex-wrap: wrap; }
.tad-episode-row label { display: flex; flex-direction: column; gap: 4px; flex: 1; min-width: 160px; }
.tad-episode-row select { padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); }
.tad-overlay { position: fixed; inset: 0; z-index: 1100; background: rgba(0, 0, 0, 0.7); display: flex; align-items: center; justify-content: center; padding: 16px; }
.tad { width: min(1500px, 100%); height: min(940px, 100%); display: flex; flex-direction: column; background: var(--surface, #12151f); border: 1px solid var(--border, #2a2f3e); border-radius: 14px; overflow: hidden; color: var(--text-primary, #fff); }
.tad-head { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-bottom: 1px solid var(--border, #2a2f3e); }
.tad-head h2 { margin: 0; font-size: var(--fs-title, 1.1rem); }
.tad-preset { min-width: 220px; }
.tad-dirty { font-size: var(--fs-meta); color: #ffa502; }
.tad-readonly { font-size: var(--fs-meta); color: var(--text-secondary, #9aa); }
.tad-x { margin-left: auto; font-size: 22px; line-height: 1; background: none; border: none; color: var(--text-secondary, #9aa); cursor: pointer; }
.tad-empty { padding: 40px; text-align: center; color: var(--text-secondary, #9aa); }
.tad-body { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(320px, 1fr); }
.tad-left { padding: 14px 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; border-right: 1px solid var(--border, #2a2f3e); }
.tad-preview { position: relative; aspect-ratio: 16 / 9; background: #000; border-radius: 10px; overflow: hidden; display: flex; align-items: center; justify-content: center; }
.tad-preview img { width: 100%; height: 100%; object-fit: contain; display: block; }
.tad-preview-empty { color: var(--text-secondary, #9aa); font-size: var(--fs-small); padding: 20px; text-align: center; }
.tad-spinner { position: absolute; top: 8px; left: 8px; padding: 3px 9px; border-radius: 999px; background: rgba(0, 0, 0, 0.65); font-size: var(--fs-caption); color: #fff; }
.tad-error { margin: 0; color: #ff6b6b; font-size: var(--fs-meta); }
.tad-title-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.tad-kind { display: flex; gap: 4px; }
.tad-kind button, .tad-tabs button { padding: 5px 10px; font-size: var(--fs-small); border-radius: 6px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.03); color: var(--text-secondary, #9aa); cursor: pointer; }
.tad-kind button.active, .tad-tabs button.active { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); background: rgba(61, 214, 183, 0.08); }
.tad-search { position: relative; flex: 1; min-width: 200px; }
.tad-search input { width: 100%; box-sizing: border-box; }
.tad-matches { position: absolute; z-index: 5; left: 0; right: 0; top: 100%; margin: 2px 0 0; padding: 4px; list-style: none; max-height: 260px; overflow-y: auto; background: var(--surface, #12151f); border: 1px solid var(--border, #2a2f3e); border-radius: 8px; }
.tad-matches button { width: 100%; text-align: left; padding: 5px 8px; background: none; border: none; color: var(--text-primary, #fff); cursor: pointer; border-radius: 5px; font-size: var(--fs-small); }
.tad-matches button:hover { background: rgba(255, 255, 255, 0.06); }
.tad-strip-block { display: flex; flex-direction: column; gap: 4px; }
.tad-strip-label { font-size: var(--fs-caption); text-transform: uppercase; letter-spacing: 0.5px; color: var(--text-secondary, #9aa); }
.tad-strip { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 4px; }
.tad-thumb { position: relative; flex: none; padding: 0; border: 2px solid transparent; border-radius: 6px; background: rgba(255, 255, 255, 0.04); cursor: pointer; overflow: hidden; color: var(--text-secondary, #9aa); font-size: var(--fs-caption); }
.tad-thumb.wide { width: 128px; height: 72px; }
.tad-thumb.logo { width: 110px; height: 50px; background: repeating-conic-gradient(#2a2f3e 0 25%, #1b2030 0 50%) 0 0 / 12px 12px; }
.tad-thumb.logo.none { background: rgba(255, 255, 255, 0.04); }
.tad-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.tad-thumb.logo img { object-fit: contain; }
.tad-thumb.active { border-color: var(--accent, #3dd6b7); }
.tad-tag { position: absolute; left: 3px; bottom: 3px; padding: 0 5px; border-radius: 999px; background: rgba(0, 0, 0, 0.7); color: #fff; font-size: 10px; }
.tad-note { margin: 0; font-size: var(--fs-caption); color: var(--text-secondary, #9aa); }
.tad-right { display: flex; flex-direction: column; min-height: 0; }
.tad-tabs { display: flex; gap: 4px; flex-wrap: wrap; padding: 12px 14px 8px; }
.tad-sections { flex: 1; overflow-y: auto; padding: 4px 14px 14px; display: flex; flex-direction: column; gap: 12px; }
.tad-section { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 10px; background: rgba(255, 255, 255, 0.015); }
.tad-section h5 { margin: 0; font-size: var(--fs-caption); font-weight: 600; letter-spacing: 0.5px; text-transform: uppercase; color: var(--text-secondary, #9aa); }
.tad-field { display: flex; flex-direction: column; gap: 4px; }
.tad-field.bool { flex-direction: row-reverse; justify-content: flex-end; align-items: center; gap: 8px; }
.tad-label { font-size: var(--fs-meta); color: var(--text-secondary, #9aa); }
.tad-help { font-size: var(--fs-caption); color: var(--text-secondary, #9aa); }
.tad input[type='text'], .tad input[type='number'], .tad select, .tad textarea { padding: 6px 8px; font-size: var(--fs-body); border-radius: 6px; border: 1px solid var(--border, #2a2f3e); background: var(--input-bg, #1b2030); color: var(--text-primary, #fff); box-sizing: border-box; font-family: inherit; }
.tad-field select, .tad-field textarea, .tad-field > input[type='text'] { width: 100%; }
.tad-slider { display: flex; gap: 8px; align-items: center; }
.tad-slider input[type='range'] { flex: 1; min-width: 0; accent-color: var(--accent, #3dd6b7); }
.tad-slider input[type='number'] { width: 84px; flex: none; }
.tad-color { display: flex; gap: 6px; align-items: center; }
.tad-color input[type='color'] { width: 34px; height: 30px; padding: 0; border: none; background: none; flex: none; }
.tad-color input[type='text'] { flex: 1; min-width: 0; }
.tad-send { margin-right: auto; }
.tad-foot { display: flex; justify-content: flex-end; gap: 8px; padding: 10px 14px; border-top: 1px solid var(--border, #2a2f3e); }
.tad-btn { padding: 6px 14px; font-size: var(--fs-small); border-radius: 7px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.04); color: var(--text-primary, #fff); cursor: pointer; }
.tad-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.tad-btn.primary { background: var(--accent, #3dd6b7); border-color: var(--accent, #3dd6b7); color: var(--accent-contrast); font-weight: 600; }
@media (max-width: 900px) {
  .tad-body { grid-template-columns: minmax(0, 1fr); overflow-y: auto; }
  .tad-left { border-right: none; overflow: visible; }
  .tad-right { min-height: auto; }
}
</style>

<style scoped>
:root[data-theme='light'] .tad-kind button.active,
:root[data-theme='light'] .tad-tabs button.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .tad-dirty { color: color-mix(in srgb, #ffa502 55%, black); }
</style>
