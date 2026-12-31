<script setup lang="ts">
import { computed, nextTick, ref, type WritableComputedRef } from 'vue'
import PostersFolder from '@/components/settings/PostersFolder.vue'
import SettingsCard from '@/components/settings/SettingsCard.vue'
import SettingsRow from '@/components/settings/SettingsRow.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useSettingsStore } from '@/stores/settings'

const props = defineProps<{
  movieSaveLocation: string
  tvShowSaveLocation: string
  collectionSaveLocation: string
  tvShowSaveMode: string
  saveBatchInSubfolder: boolean
  saveToAssetFolderOnSend: boolean
  outputFormat: string
  jpgQuality: number
  pngCompression: number
  webpQuality: number
  serverUploadFormat?: 'png' | 'jpeg'
  titleCardUploadFormat?: 'png' | 'jpeg'
  titleCardJpgQuality?: number
  unsavedChanges: boolean
  // Per-section unsaved flags from SettingsView.vue (sectionsWithChanges)
  changed?: Record<string, boolean>
  imageQualityChanged?: boolean
  kometaCompatibility: boolean
}>()

const emit = defineEmits<{
  'update:kometaCompatibility': [value: boolean]
  'update:movieSaveLocation': [value: string]
  'update:tvShowSaveLocation': [value: string]
  'update:collectionSaveLocation': [value: string]
  'update:tvShowSaveMode': [value: string]
  'update:saveBatchInSubfolder': [value: boolean]
  'update:saveToAssetFolderOnSend': [value: boolean]
  'update:outputFormat': [value: string]
  'update:jpgQuality': [value: number]
  'update:pngCompression': [value: number]
  'update:webpQuality': [value: number]
  'update:serverUploadFormat': [value: 'png' | 'jpeg']
  'update:titleCardUploadFormat': [value: 'png' | 'jpeg']
  'update:titleCardJpgQuality': [value: number]
  'save': []
}>()

const settingsStore = useSettingsStore()
const localMovieSaveLocation = computed({
  get: () => props.movieSaveLocation,
  set: (val) => emit('update:movieSaveLocation', val)
})

const localTvShowSaveLocation = computed({
  get: () => props.tvShowSaveLocation,
  set: (val) => emit('update:tvShowSaveLocation', val)
})

const localCollectionSaveLocation = computed({
  get: () => props.collectionSaveLocation,
  set: (val) => emit('update:collectionSaveLocation', val)
})

const localTvShowSaveMode = computed({
  get: () => props.tvShowSaveMode,
  set: (val) => emit('update:tvShowSaveMode', val)
})

const localSaveBatchInSubfolder = computed({
  get: () => props.saveBatchInSubfolder,
  set: (val) => emit('update:saveBatchInSubfolder', val)
})

const localSaveToAssetFolderOnSend = computed({
  get: () => props.saveToAssetFolderOnSend,
  set: (val) => emit('update:saveToAssetFolderOnSend', val)
})

const localOutputFormat = computed({
  get: () => props.outputFormat,
  set: (val) => emit('update:outputFormat', val)
})

const localJpgQuality = computed({
  get: () => props.jpgQuality,
  set: (val) => emit('update:jpgQuality', val)
})

const localPngCompression = computed({
  get: () => props.pngCompression,
  set: (val) => emit('update:pngCompression', val)
})

const localWebpQuality = computed({
  get: () => props.webpQuality,
  set: (val) => emit('update:webpQuality', val)
})

// v2.2.0: posters sent to media servers as JPEG instead of PNG (off by default)
const localJpegUploads = computed({
  get: () => props.serverUploadFormat === 'jpeg',
  set: (val: boolean) => emit('update:serverUploadFormat', val ? 'jpeg' : 'png')
})

// v2.2.0-beta.18: title cards have their own upload format (JPEG by default)
const localTitleCardFormat = computed({
  get: () => (props.titleCardUploadFormat === 'png' ? 'png' : 'jpeg'),
  set: (val: 'png' | 'jpeg') => emit('update:titleCardUploadFormat', val)
})

const localTitleCardQuality = computed({
  get: () => props.titleCardJpgQuality ?? 85,
  set: (val: number) => emit('update:titleCardJpgQuality', val)
})

interface SavePreset {
  key: string
  label: string
  description: string
  movie: string
  tv: string
}

// The {filename} token resolves to "poster" (movies, TV series poster) or "SeasonNN"
// (TV season poster) at save time — see backend/save_paths.py. Flat and Asset folders
// both use {filename} for per-item naming (poster vs SeasonNN) so movie and season
// posters never collide on disk — they differ only in whether that filename sits
// directly in the library folder (Flat) or inside a per-title subfolder (Asset
// folders, Kometa's own on-disk convention). "Flat" here is Simposter's own take,
// not a Kometa convention — Kometa itself has no flat-file layout for season posters.
const LEGACY_DEFAULT_MOVIE = '/config/output/{library}/{title}.jpg'
const PRESETS: SavePreset[] = [
  {
    key: 'default',
    label: 'Default',
    description: 'One file per item in each library folder.',
    movie: '/config/output/{library}/{title} ({year}).jpg',
    tv: '/config/output/{library}/{title} ({year}).jpg',
  },
  {
    key: 'flat',
    label: 'Flat',
    description: 'Title (Year) files in each library folder, no subfolders.',
    movie: '/config/output/{library}/{title} ({year}).jpg',
    tv: '/config/output/{library}/{title} ({year}) {filename}.jpg',
  },
  {
    key: 'assetFolders',
    label: 'Kometa asset folders',
    description: 'A folder per movie or show, ready for Kometa.',
    movie: '/config/output/{library}/{title} ({year})/{filename}.jpg',
    tv: '/config/output/{library}/{title} ({year})/{filename}.jpg',
  },
]

// Explicit "I want to hand-edit" override — lets a user unlock the fields from a
// preset baseline without having typed anything yet (so activePresetKey would still
// otherwise match that preset exactly).
const customUnlocked = ref(false)

const activePresetKey = computed(() => {
  // Default used to save movies as {title}.jpg, so two movies with the
  // same title overwrote each other. That older path still counts as Default.
  const movie = localMovieSaveLocation.value === LEGACY_DEFAULT_MOVIE ? PRESETS[0]!.movie : localMovieSaveLocation.value
  const match = PRESETS.find(p => p.movie === movie && p.tv === localTvShowSaveLocation.value)
  return match ? match.key : 'custom'
})

const isCustomActive = computed(() => customUnlocked.value || activePresetKey.value === 'custom')

const applyPreset = (preset: SavePreset) => {
  customUnlocked.value = false
  localMovieSaveLocation.value = preset.movie
  localTvShowSaveLocation.value = preset.tv
}

const unlockCustom = () => {
  customUnlocked.value = true
}

// The flat/nested structure toggle only affects templates that don't use the newer
// {filename} token — Kometa presets always include it, so the toggle would have no
// effect there and is hidden to avoid implying it does something.
const showTvStructureMode = computed(() => !localTvShowSaveLocation.value.includes('{filename}'))

// ---- Live examples -------------------------------------------------------
// A faithful port of backend/save_paths.py's apply_save_location_variables(),
// _sanitize() and resolve_save_path()'s extension handling, so the examples
// show exactly the file a save would write. Keep the two in step.

interface SampleCtx {
  title: string
  year?: number
  season?: number | null
  isTv: boolean
  library: string
  key: string
  folder?: string
}

const SAMPLE_MOVIE: SampleCtx = { title: 'Inception', year: 2010, isTv: false, library: 'Movies', key: '12345', folder: 'Inception (2010)' }
const SAMPLE_SHOW: SampleCtx = { title: 'Breaking Bad', year: 2008, isTv: true, library: 'TV Shows', key: '67890', folder: 'Breaking Bad (2008)', season: null }
const SAMPLE_SEASON: SampleCtx = { ...SAMPLE_SHOW, season: 1 }
const SAMPLE_COLLECTION: SampleCtx = { title: 'The Dark Knight Collection', isTv: false, library: 'Movies', key: '555' }

const pad2 = (n: number) => String(n).padStart(2, '0')
const replaceAll = (s: string, find: string, rep: string) => s.split(find).join(rep)

function substitute(template: string, ctx: SampleCtx, tvMode: string): string {
  let r = template
  r = replaceAll(r, '{library}', ctx.library)
  r = replaceAll(r, '{year}', ctx.year ? String(ctx.year) : '')
  r = replaceAll(r, '{key}', ctx.key)
  r = replaceAll(r, '{folder}', ctx.folder || ctx.title)
  const season = ctx.isTv && ctx.season != null ? ctx.season : null
  if (r.includes('{filename}')) {
    r = replaceAll(r, '{filename}', season != null ? `Season${pad2(season)}` : 'poster')
    r = replaceAll(r, '{title}', ctx.title)
    r = replaceAll(r, '{season}', season != null ? `s${pad2(season)}` : '')
  } else if (ctx.isTv) {
    const nested = tvMode === 'nested'
    if (season != null) {
      const s = `s${pad2(season)}`
      r = replaceAll(r, '{title}', nested ? `${ctx.title}/${s}` : `${ctx.title} - ${s}`)
      r = replaceAll(r, '{season}', s)
    } else {
      r = replaceAll(r, '{title}', nested ? `${ctx.title}/series` : `${ctx.title} - series`)
      r = replaceAll(r, '{season}', '')
    }
  } else {
    r = replaceAll(r, '{title}', ctx.title)
    r = replaceAll(r, '{season}', ctx.season ? `s${pad2(ctx.season)}` : '')
  }
  r = replaceAll(r, '//', '/')
  r = r.split(/\s+/).filter(Boolean).join(' ')
  r = r.replace(/\s*[-_]\s*\./g, '.')
  r = r.replace(/\s*\(\s*\)/g, '')
  r = r.replace(/\s*\[\s*\]/g, '')
  r = r.replace(/\s{2,}/g, ' ')
  return r
}

const outputExt = computed(() => '.' + (localOutputFormat.value || 'jpg'))

// Characters the backend's _sanitize() removes (Windows/Linux-illegal + control).
const ILLEGAL_CHARS = new Set(['<', '>', ':', '"', '\\', '|', '?', '*'])

function resolveExample(template: string, ctx: SampleCtx): string {
  if (!template) return ''
  const substituted = substitute(template, ctx, localTvShowSaveMode.value)
  const safe = Array.from(substituted).filter(c => !ILLEGAL_CHARS.has(c) && c.charCodeAt(0) >= 32).join('').trim()
  const parts = safe.split('/')
  const name = parts.pop() || ''
  const dot = name.lastIndexOf('.')
  const file = dot > 0 ? name.slice(0, dot) + outputExt.value : `${name}/poster${outputExt.value}`
  const full = [...parts, file].join('/')
  return full.startsWith('/config/output/') ? full.slice('/config/output/'.length) : full
}

function examplesFor(movieTpl: string, tvTpl: string) {
  return [
    { label: 'Movie', path: resolveExample(movieTpl, SAMPLE_MOVIE) },
    { label: 'Show', path: resolveExample(tvTpl, SAMPLE_SHOW) },
    { label: 'Season', path: resolveExample(tvTpl, SAMPLE_SEASON) },
  ]
}

// ---- Custom templates ----------------------------------------------------

type FieldKey = 'movie' | 'tv' | 'collection'

const VAR_HELP: Record<string, string> = {
  '{library}': 'Library name, e.g. "Movies"',
  '{title}': 'Title, e.g. "Inception"',
  '{year}': 'Release year, e.g. 2010',
  '{folder}': "The item's real folder name on disk (from the media server); falls back to the title. Show level only for TV.",
  '{key}': "The item's id on the media server",
  '{filename}': '"poster", or "Season01" for a season poster (Kometa asset naming)',
  '{season}': 'Season as "s01" (season posters only)',
}

const TEMPLATE_FIELDS: { key: FieldKey; label: string; placeholder: string; vars: string[] }[] = [
  { key: 'movie', label: 'Movies', placeholder: '/config/output/{library}/{title} ({year}).jpg', vars: ['{library}', '{title}', '{year}', '{folder}', '{key}', '{filename}'] },
  { key: 'tv', label: 'TV shows and seasons', placeholder: '/config/output/{library}/{title} ({year})/{filename}.jpg', vars: ['{library}', '{title}', '{year}', '{folder}', '{season}', '{filename}'] },
  { key: 'collection', label: 'Collections', placeholder: '/config/output/{library}/Collections/{title}.jpg', vars: ['{library}', '{title}', '{key}', '{filename}'] },
]

function templateModel(key: FieldKey): WritableComputedRef<string> {
  return key === 'movie' ? localMovieSaveLocation : key === 'tv' ? localTvShowSaveLocation : localCollectionSaveLocation
}

function fieldExample(key: FieldKey): string {
  const tpl = templateModel(key).value
  if (key === 'movie') return resolveExample(tpl, SAMPLE_MOVIE)
  if (key === 'collection') return resolveExample(tpl, SAMPLE_COLLECTION)
  return `${resolveExample(tpl, SAMPLE_SHOW)}  ·  ${resolveExample(tpl, SAMPLE_SEASON)}`
}

const inputRefs: Partial<Record<FieldKey, HTMLInputElement>> = {}
function setInputRef(key: FieldKey, el: unknown) {
  if (el instanceof HTMLInputElement) inputRefs[key] = el
}

function insertVar(key: FieldKey, token: string) {
  const model = templateModel(key)
  const el = inputRefs[key]
  const value = model.value || ''
  const start = el?.selectionStart ?? value.length
  const end = el?.selectionEnd ?? value.length
  model.value = value.slice(0, start) + token + value.slice(end)
  nextTick(() => {
    if (!el) return
    el.focus()
    const pos = start + token.length
    el.setSelectionRange(pos, pos)
  })
}
</script>

<template>
  <div class="tab-content">
    <SettingsCard title="Image quality" :unsaved="imageQualityChanged">
      <SettingsRow label="Format" help="For Preview and Save to Disk. Posters are sent as lossless PNG when it fits, unless you pick JPEG below."
        more="A send uses PNG when it's under the server's upload size limit, otherwise a high-quality JPEG. Resending an already-saved file (e.g. from Local Assets) reuses that file as it is, so a file saved at a lower quality here is resent at that quality.">
        <template #default="{ id }">
          <select :id="id" v-model="localOutputFormat">
            <option value="jpg">JPEG</option>
            <option value="png">PNG</option>
            <option value="webp">WebP</option>
          </select>
        </template>
      </SettingsRow>
      <SettingsRow v-if="localOutputFormat === 'jpg'" label="JPEG quality">
        <template #default="{ id }"><input :id="id" v-model.number="localJpgQuality" type="range" min="1" max="100" step="1" /><output>{{ localJpgQuality }}%</output></template>
      </SettingsRow>
      <SettingsRow v-else-if="localOutputFormat === 'png'" label="PNG compression" help="0 fast, 9 smallest.">
        <template #default="{ id }"><input :id="id" v-model.number="localPngCompression" type="range" min="0" max="9" step="1" /><output>{{ localPngCompression }}</output></template>
      </SettingsRow>
      <SettingsRow v-else label="WebP quality">
        <template #default="{ id }"><input :id="id" v-model.number="localWebpQuality" type="range" min="1" max="100" step="1" /><output>{{ localWebpQuality }}</output></template>
      </SettingsRow>
      <SettingsRow label="Send posters to media servers as JPEG" help="Off: lossless PNG. On: JPEG at the quality above (90 at the least), with full colour detail."
        more="About 6 times smaller on your media server's disk and faster to send. Very sharp overlay text and thin edges can show faint smudging up close.">
        <template #default="{ id }"><input :id="id" v-model="localJpegUploads" type="checkbox" role="switch" /></template>
      </SettingsRow>
      <SettingsRow label="Title card upload format" help="Title cards are photo-like 16:9 pictures, so JPEG looks the same as PNG at a fraction of the size."
        more="At 85 a 1920x1080 card is usually a sixth of the PNG's size or less. A card that's already a smaller JPEG (from MediUX or your server) goes as it is. TitleCardMaker uses about 70. PNG sends them lossless, like posters.">
        <template #default="{ id }">
          <select :id="id" v-model="localTitleCardFormat">
            <option value="jpeg">JPEG</option>
            <option value="png">PNG</option>
          </select>
        </template>
      </SettingsRow>
      <SettingsRow v-if="localTitleCardFormat === 'jpeg'" label="Title card JPEG quality">
        <template #default="{ id }"><input :id="id" v-model.number="localTitleCardQuality" type="range" min="50" max="100" step="1" /><output>{{ localTitleCardQuality }}</output></template>
      </SettingsRow>
    </SettingsCard>

    <SettingsCard title="Saving to disk" :unsaved="changed?.output">
      <SettingsRow label="File naming" group wide help="How Save to Disk names its files. The examples update as you choose. Paths are shown inside /config/output.">
      <div class="layout-grid">
        <button
          v-for="preset in PRESETS"
          :key="preset.key"
          type="button"
          class="layout-card"
          :class="{ active: !isCustomActive && activePresetKey === preset.key }"
          @click="applyPreset(preset)"
        >
          <span class="layout-title">{{ preset.label }}</span>
          <span class="layout-desc">{{ preset.description }}</span>
          <span class="layout-example">
            <span v-for="line in examplesFor(preset.movie, preset.tv)" :key="line.label" class="example-line">
              <span class="example-kind">{{ line.label }}</span>
              <code>{{ line.path }}</code>
            </span>
          </span>
        </button>
      </div>
      </SettingsRow>
      <SettingsRow label="Custom file names" group wide advanced :changed="isCustomActive" help="Write your own naming with variables like {title} and {year}.">
          <div class="layout-grid">
            <button
              type="button"
              class="layout-card"
              :class="{ active: isCustomActive }"
              @click="unlockCustom"
            >
              <span class="layout-title">Custom</span>
              <span class="layout-desc">Write your own naming with variables like {title} and {year}.</span>
              <span v-if="isCustomActive" class="layout-example">
                <span v-for="line in examplesFor(localMovieSaveLocation, localTvShowSaveLocation)" :key="line.label" class="example-line">
                  <span class="example-kind">{{ line.label }}</span>
                  <code>{{ line.path }}</code>
                </span>
              </span>
            </button>
          </div>
          <!-- Templates: only when Custom is chosen -->
          <div v-if="isCustomActive" class="custom-fields">
            <div v-for="field in TEMPLATE_FIELDS" :key="field.key" class="template-field">
              <span class="label-text">{{ field.label }}</span>
              <input
                :ref="el => setInputRef(field.key, el)"
                :value="templateModel(field.key).value"
                type="text"
                :placeholder="field.placeholder"
                @input="templateModel(field.key).value = ($event.target as HTMLInputElement).value"
              />
              <div class="var-chips">
                <button
                  v-for="v in field.vars"
                  :key="v"
                  type="button"
                  class="var-chip"
                  :title="VAR_HELP[v]"
                  @click="insertVar(field.key, v)"
                >{{ v }}</button>
              </div>
              <span class="help-text">e.g. <code>{{ fieldExample(field.key) }}</code></span>
            </div>
          </div>

      </SettingsRow>
      <SettingsRow v-if="showTvStructureMode" label="Show and season posters">
        <template #default="{ id }">
          <select :id="id" v-model="localTvShowSaveMode">
            <option value="flat">All in the library folder</option>
            <option value="nested">In a folder per show</option>
          </select>
        </template>
      </SettingsRow>
      <SettingsRow label="Put each batch run in its own folder" help="e.g. batch-2025-01-08-143022/Movies/…">
        <template #default="{ id }"><input :id="id" v-model="localSaveBatchInSubfolder" type="checkbox" role="switch" /></template>
      </SettingsRow>
    </SettingsCard>

    <PostersFolder />

    <SettingsCard title="Kometa" description="Only if you run Kometa on the same libraries." :unsaved="changed?.kometa">
      <SettingsRow v-if="settingsStore.plexActive.value" label="Kometa compatibility" help="Plex only. Takes Kometa's &quot;Overlay&quot; label off when a poster is sent, so Kometa puts its overlays on the new one.">
        <template #default="{ id }"><input :id="id" type="checkbox" role="switch" :checked="kometaCompatibility" @change="emit('update:kometaCompatibility', ($event.target as HTMLInputElement).checked)" /></template>
      </SettingsRow>
      <SettingsRow label="Also save a copy when sending to a media server" help="For Kometa's asset folders. Off: only Simposter keeps them, to send again.">
        <template #default="{ id }"><input :id="id" v-model="localSaveToAssetFolderOnSend" type="checkbox" role="switch" /></template>
      </SettingsRow>
      <SettingsRow label="Name files the way Kometa reads them" group :help="activePresetKey === 'assetFolders' ? 'In use: a folder for each movie or show.' : 'Sets File naming to Kometa asset folders.'">
        <UiButton :disabled="activePresetKey === 'assetFolders'" @click="applyPreset(PRESETS.find(p => p.key === 'assetFolders')!)">{{ activePresetKey === 'assetFolders' ? 'In use' : 'Use Kometa names' }}</UiButton>
      </SettingsRow>
      <SettingsRow label="Kometa's overlay files" group help="Import them, or let Simposter read them again on a schedule.">
        <router-link :to="{ name: 'overlay-config-manager', query: { section: 'advanced' } }">Open Designs, Overlays</router-link>
      </SettingsRow>
    </SettingsCard>
  </div>
</template>

<style scoped>
.layout-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 10px;
}

.layout-card {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  text-align: left;
  padding: 14px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  color: var(--text-primary);
  font-weight: 400;
}

.layout-card:hover:not(:disabled) {
  border-color: var(--accent);
  transform: none;
}

.layout-card.active {
  border-color: var(--accent);
  background: rgba(61, 214, 183, 0.08);
  box-shadow: 0 0 0 1px var(--accent) inset;
}

.layout-title {
  font-weight: 600;
  font-size: var(--fs-body);
}

.layout-desc {
  font-size: var(--fs-meta);
  color: var(--text-muted);
}

.layout-example {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 6px;
}

.example-line {
  display: grid;
  grid-template-columns: 48px 1fr;
  gap: 6px;
  align-items: baseline;
}

.example-kind {
  font-size: var(--fs-caption);
  color: var(--text-muted);
}

.example-line code {
  font-family: var(--font-mono);
  font-size: var(--fs-caption);
  color: var(--accent);
  word-break: break-all;
}

.root-note {
  margin-top: 8px;
}

.custom-fields {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
}

.template-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.var-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.var-chip {
  padding: 3px 8px;
  font-size: var(--fs-meta);
  font-family: var(--font-mono);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: var(--accent);
}

.layout-grid, .custom-fields { width: 100%; }
.layout-card { cursor: pointer; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .example-line code { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .var-chip { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
