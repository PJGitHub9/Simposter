<script setup lang="ts">
// Type-in editing of one preset (Template Manager). No live render: values are
// typed and saved. Series values save through /api/presets/save (a merge, so
// keys this form doesn't show are kept; season config untouched). Season
// values save through /api/presets/save-season-options with the full resolved
// season object, which the backend reduces to a diff. Seasons inherit any
// value they haven't overridden, overlays included.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { useNotification } from '@/composables/useNotification'
import { FIELD_GROUPS, changedFieldPayload, fieldsFor, fromDisplay, isFieldVisible, prefillFor, toDisplay, type PresetField } from '@/services/presetFields'
import { presetOverlayLists, type OverlayLists, type PresetOverlayLists } from '@/services/presetOverlayLists'
import OverlayCheckNote from '@/components/common/OverlayCheckNote.vue'
import PresetOverlayList from './PresetOverlayList.vue'
import { useSettingsStore } from '@/stores/settings'

type PresetLike = { id: string; name?: string; options: Record<string, any>; season_options?: Record<string, any> | null }

// allPresets: every template's presets; this template's are offered as fallback presets.
const props = defineProps<{
  templateId: string
  preset: PresetLike
  allPresets?: Record<string, { presets: { id: string; name?: string }[] }>
  /** The tab it opens on. */
  startGroup?: 'overlays'
}>()
// `saved` carries the overlay lists before and after, so the page can offer a refresh.
const emit = defineEmits<{ saved: [lists: { before: PresetOverlayLists; after: PresetOverlayLists }]; 'dirty-change': [dirty: boolean] }>()

const apiBase = getApiBase()
const { success, error: notifyError } = useNotification()

const fields = computed(() => fieldsFor(props.templateId))
const hasSeason = computed(() => !['kometa', 'thumbart', 'titlecard', 'backdrop', 'collection'].includes(props.templateId))
// v1.9.162: collection posters (Kometa or Simposter) get no overlays.
const hasOverlays = computed(() => props.templateId !== 'kometa' && props.templateId !== 'collection')
// v1.9.128: a title card preset's overlays are drawn on the server's own title
// cards, so it offers the Title card overlays; every other preset the poster ones.
const isCard = computed(() => props.templateId === 'titlecard')
// v1.9.136: a thumb art preset carries Thumb art overlays.
// v1.9.161: backdrop presets are drawn on the same 16:9 canvas and take the same overlays.
const isThumb = computed(() => props.templateId === 'thumbart' || props.templateId === 'backdrop')
const overlayShape = computed(() => (isCard.value ? 'card' : isThumb.value ? 'thumb' : 'poster'))
const view = ref<'series' | 'season'>('series')
const group = ref<(typeof FIELD_GROUPS)[number]['id'] | 'overlays'>(props.startGroup || 'image')
const saving = ref(false)

const seriesValues = ref<Record<string, unknown>>({})
const loadedSeries = ref<Record<string, unknown>>({}) // as loaded, to send only what changed
const seasonEdits = ref<Record<string, unknown>>({})
const seriesLists = ref<OverlayLists>({ ids: [], below: [] })
const seasonLists = ref<OverlayLists>({ ids: [], below: [] })
const seasonOverride = ref(false)
const baseline = ref('')

const seasonDiff = computed<Record<string, any>>(() => props.preset.season_options || {})

function load() {
  const o = props.preset.options || {}
  const values: Record<string, unknown> = {}
  for (const f of fields.value) values[f.key] = toDisplay(f, o[f.key])
  seriesValues.value = values
  loadedSeries.value = { ...values }
  seasonEdits.value = {}
  const lists = presetOverlayLists(o, seasonDiff.value)
  seriesLists.value = lists.series
  seasonLists.value = lists.season
  seasonOverride.value = Array.isArray(seasonDiff.value.overlay_config_ids)
  baseline.value = snapshot()
}

// A season value: an edit made here, else the stored season override, else the series value.
function seasonValue(f: PresetField): unknown {
  if (f.key in seasonEdits.value) return seasonEdits.value[f.key]
  if (f.key in seasonDiff.value) return toDisplay(f, seasonDiff.value[f.key])
  return seriesValues.value[f.key]
}

function valueOf(f: PresetField): unknown {
  return view.value === 'season' ? seasonValue(f) : seriesValues.value[f.key]
}

function setValue(f: PresetField, v: unknown) {
  // Turning on a title card's second text box fills its empty fields (v1.9.169).
  const shown: Record<string, unknown> = {}
  for (const g of fields.value) shown[g.key] = valueOf(g)
  const fill = prefillFor(f.key, v, shown)
  if (view.value === 'season') seasonEdits.value = { ...seasonEdits.value, ...fill, [f.key]: v }
  else seriesValues.value = { ...seriesValues.value, ...fill, [f.key]: v }
}

function differsFromSeries(f: PresetField): boolean {
  return view.value === 'season' && String(seasonValue(f)) !== String(seriesValues.value[f.key])
}

function snapshot(): string {
  return JSON.stringify([seriesValues.value, seasonEdits.value, seriesLists.value, seasonOverride.value ? seasonLists.value : null])
}
const dirty = computed(() => baseline.value !== '' && snapshot() !== baseline.value)
watch(dirty, d => emit('dirty-change', d))

const fieldByKey = computed(() => new Map(fields.value.map(f => [f.key, f])))
const shownValueOf = (key: string): unknown => {
  const f = fieldByKey.value.get(key)
  return f ? valueOf(f) : undefined
}
const fieldInView = (f: PresetField) => !(f.seriesOnly && view.value === 'season')

// Tabs that have something to show for this template and view (Fallback is series-only).
const availableGroups = computed(() =>
  FIELD_GROUPS.filter(g => fields.value.some(f => f.group === g.id && fieldInView(f))),
)
watch(availableGroups, gs => {
  if (group.value !== 'overlays' && !gs.some(g => g.id === group.value)) group.value = 'image'
})

// The current tab's visible fields, under their sub-headings. Fields whose
// setting is off (e.g. shadow details while the shadow is off) are hidden but kept.
const sections = computed(() => {
  const out: { title: string; fields: PresetField[] }[] = []
  for (const f of fields.value) {
    if (f.group !== group.value || !fieldInView(f) || !isFieldVisible(f, shownValueOf)) continue
    const title = f.section || ''
    let sec = out.find(s => s.title === title)
    if (!sec) out.push((sec = { title, fields: [] }))
    sec.fields.push(f)
  }
  return out
})

// A fallback preset is always one of this template's own presets (other than this one).
const fallbackPresetChoices = computed(() =>
  (props.allPresets?.[props.templateId]?.presets || []).filter(p => p.id !== props.preset.id))

// Plain-English summary of the fallback rules (Fallback tab), plus warnings
// for setups that can't work. Mirrors backend/tmdb_render.py's selection order.
const settingsStore = useSettingsStore()
const fallbackSummary = computed(() => {
  const val = (k: string) => String(seriesValues.value[k] ?? '')
  const name = (id: string) => {
    const p = (props.allPresets?.[props.templateId]?.presets || []).find(x => x.id === id)
    return p ? `"${p.name || p.id}"` : null
  }
  const self = `"${props.preset.name || props.preset.id}"`
  const action = (act: string, presetId: string, cont: string) =>
    act === 'skip' ? 'skip the title (nothing is sent)'
      : act === 'template' ? `switch to ${presetId ? (name(presetId) ?? `"${presetId}"`) : 'the first design'}`
      : cont
  const lines: string[] = []
  const warnings: string[] = []
  if (props.templateId === 'thumbart' || props.templateId === 'backdrop') {
    // Thumb art (v1.9.102): the backdrop's choice and fallback, backend/batch_art.py.
    const bf = val('backdrop_filter') || 'textless'
    const bAct = val('fallbackBackdropAction') || 'continue'
    if (bf === 'all') lines.push('Backdrop: the first backdrop in your source order is used, so the fallback never applies.')
    else {
      const how = bAct === 'skip' ? (props.templateId === 'backdrop' ? 'no backdrop is sent for that title' : 'no thumb art is made for that title')
        : bAct === 'template' ? `switch to ${val('fallbackBackdropPreset') ? (name(val('fallbackBackdropPreset')) ?? `"${val('fallbackBackdropPreset')}"`) : 'another design (pick one)'}, which picks its own kind of backdrop`
        : 'use the first available backdrop'
      lines.push(`No ${bf === 'textless' ? 'textless' : 'with-text'} backdrop → ${how}.`)
    }
    const id = val('fallbackBackdropPreset')
    if (bAct === 'template' && id && !name(id)) warnings.push(`The fallback design "${id}" no longer exists, so the first available backdrop is used.`)
    return { lines, warnings }
  }
  const filter = val('poster_filter') || 'all'
  const pAct = val('fallbackPosterAction') || 'continue'
  const lAct = val('fallbackLogoAction') || 'continue'
  const wantsLogo = (val('logo_mode') || 'original') !== 'none'
  if (filter === 'all') {
    lines.push('Poster: the first poster in your source order is used, so the poster fallback never applies.')
  } else {
    const kind = filter === 'textless' ? 'textless' : 'with-text'
    lines.push(`No ${kind} poster → ${action(pAct, val('fallbackPosterPreset'), 'use the first available poster')}.`)
  }
  if (!wantsLogo) {
    lines.push('Logo: this design uses no logo, so the logo fallback never applies.')
  } else {
    lines.push(`No logo → ${action(lAct, val('fallbackLogoPreset'), 'make the poster without a logo')}.`)
    if (filter !== 'all' && pAct === 'template' && lAct !== 'continue')
      lines.push('If the poster fallback already switched designs, a missing logo just renders without one.')
  }
  if ((filter !== 'all' && pAct !== 'continue') || wantsLogo)
    lines.push(`With Retry on (System, Tasks), titles that got another design, no logo or nothing at all are tried again and get ${self} once the art appears.`)
  if (filter !== 'all' && pAct === 'continue')
    lines.push('A poster with text stays until you send the title again.')
  for (const [act, key, what] of [[pAct, 'fallbackPosterPreset', 'poster'], [lAct, 'fallbackLogoPreset', 'logo']] as const) {
    const id = val(key)
    if (act === 'template' && id && !name(id)) warnings.push(`The ${what} fallback design "${id}" no longer exists, so that fallback does nothing.`)
  }
  const order = (settingsStore.apiOrder.value || []).map(String)
  const mediuxOn = !!settingsStore.mediux.value?.enabled
  if (filter === 'textless' && mediuxOn && order[0] === 'mediux')
    warnings.push('MediUX is first in your source order, but MediUX posters always have text, so with "Textless only" they are never picked.')
  return { lines, warnings }
})

// Overlay configs and fonts for the dropdowns (fetched once per page load).
const overlayConfigs = ref<{ id: string; name: string }[]>([])
const overlayConfigsLoaded = ref(false)
// v1.9.147: with no overlays of this kind yet, the Overlays tab says so and
// links to the right part of the Overlays page (it used to show only "No overlays").
const overlayKindName = computed(() => (overlayShape.value === 'card' ? 'title card' : overlayShape.value === 'thumb' ? 'thumb art' : 'poster'))
const overlayCount = computed(() => seriesLists.value.ids.length)
const fonts = ref<string[]>([])
onMounted(async () => {
  load()
  try {
    const [oc, fo] = await Promise.all([
      hasOverlays.value ? fetch(`${apiBase}/api/overlay-configs`).then(r => r.json()) : Promise.resolve({ configs: [] }),
      fetch(`${apiBase}/api/fonts`).then(r => r.json()),
    ])
    overlayConfigs.value = (oc.configs || [])
      .filter((c: any) => ((c.shape === 'card' || c.shape === 'thumb') ? c.shape : 'poster') === overlayShape.value)
      .map((c: any) => ({ id: c.id, name: c.name }))
    overlayConfigsLoaded.value = true
    fonts.value = fo.fonts || []
  } catch {
    // dropdowns stay empty; typing still works
  }
})
// A reload (e.g. after another card saved) must not wipe edits made here.
watch(() => props.preset, () => { if (!dirty.value) load() })
onBeforeUnmount(() => { if (dirty.value) emit('dirty-change', false) })

const shownLists = computed<OverlayLists>(() =>
  view.value === 'season' && !seasonOverride.value ? seriesLists.value : view.value === 'season' ? seasonLists.value : seriesLists.value,
)
function setLists(v: OverlayLists) {
  if (view.value === 'season') seasonLists.value = v
  else seriesLists.value = v
}
function overrideSeason() {
  seasonOverride.value = true
  seasonLists.value = { ids: [...seriesLists.value.ids], below: [...seriesLists.value.below] }
}

function fieldPayload(values: Record<string, unknown>, keys: Iterable<string>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const key of keys) {
    const f = fields.value.find(x => x.key === key)
    if (!f) continue
    const v = fromDisplay(f, values[key])
    if (v !== null) out[key] = v
  }
  return out
}

async function post(url: string, body: unknown) {
  const res = await fetch(`${apiBase}${url}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
}

async function save() {
  if (!dirty.value || saving.value) return
  saving.value = true
  const before = presetOverlayLists(props.preset.options || {}, seasonDiff.value)
  try {
    // Series: only the fields that changed, plus both overlay lists (always sent, [] when empty).
    // Untouched fields are never sent (the endpoint merges, so they stay as stored).
    const seriesOptions: Record<string, any> = changedFieldPayload(fields.value, loadedSeries.value, seriesValues.value)
    // A fallback action other than "use a different preset" clears its target.
    for (const kind of ['Poster', 'Logo']) {
      const action = seriesOptions[`fallback${kind}Action`]
      if (action !== undefined && action !== 'template') {
        seriesOptions[`fallback${kind}Template`] = ''
        seriesOptions[`fallback${kind}Design`] = ''
      } else if (action === 'template' || seriesOptions[`fallback${kind}Design`] !== undefined) {
        // The fallback always uses this preset's own template; the renderer
        // needs it stored next to the fallback preset.
        seriesOptions[`fallback${kind}Template`] = props.templateId
      }
    }
    if (hasOverlays.value) {
      seriesOptions.overlay_config_ids = [...seriesLists.value.ids]
      seriesOptions.overlay_config_ids_below = [...seriesLists.value.below]
    }
    if (Object.keys(seriesOptions).length) {
      await post('/api/presets/save', {
        template_id: props.templateId,
        preset_id: props.preset.id,
        name: props.preset.name || props.preset.id,
        options: seriesOptions,
      })
    }
    const newBase = { ...(props.preset.options || {}), ...seriesOptions }

    let newSeasonDiff: Record<string, any> | null = props.preset.season_options || null
    const seasonChanged = Object.keys(seasonEdits.value).length > 0 || seasonOverride.value
    if (hasSeason.value && seasonChanged) {
      // Full resolved season object; the backend keeps only what differs from the series.
      const resolved: Record<string, any> = {
        ...newBase,
        ...seasonDiff.value,
        ...fieldPayload(seasonEdits.value, Object.keys(seasonEdits.value)),
      }
      const lists = seasonOverride.value ? seasonLists.value : seriesLists.value
      resolved.overlay_config_ids = [...lists.ids]
      resolved.overlay_config_ids_below = [...lists.below]
      await post('/api/presets/save-season-options', {
        template_id: props.templateId,
        preset_id: props.preset.id,
        season_options: resolved,
      })
      newSeasonDiff = resolved
    }
    success(`Saved "${props.preset.name || props.preset.id}"`)
    baseline.value = snapshot()
    emit('dirty-change', false)
    emit('saved', { before, after: presetOverlayLists(newBase, newSeasonDiff) })
  } catch (e) {
    notifyError(`Couldn't save: ${e instanceof Error ? e.message : e}`)
  } finally {
    saving.value = false
  }
}

function cancel() {
  load()
}

defineExpose({ dirty })
</script>

<template>
  <div class="pef">
    <div class="pef-top">
      <div v-if="hasSeason" class="pef-switch" role="tablist">
        <button type="button" :class="{ active: view === 'series' }" @click="view = 'series'">Series / Movie</button>
        <button type="button" :class="{ active: view === 'season' }" @click="view = 'season'">Season</button>
      </div>
      <div class="pef-groups" role="tablist">
        <button v-for="g in availableGroups" :key="g.id" type="button" :class="{ active: group === g.id }" @click="group = g.id">{{ g.label }}</button>
        <button v-if="hasOverlays" type="button" :class="{ active: group === 'overlays' }" @click="group = 'overlays'">Overlays<span v-if="overlayCount" class="pef-count">{{ overlayCount }}</span></button>
      </div>
    </div>
    <p v-if="view === 'season'" class="pef-note">Season posters use the series value unless one is set here (marked "season").</p>

    <p v-if="group === 'overlays' && isCard" class="pef-note">These overlays go on every title card made with this design: cards Simposter designs, and the server's own cards for shows set to keep them with this design's overlays.</p>
    <p v-if="group === 'overlays' && isThumb" class="pef-note">These overlays go on every {{ templateId === 'backdrop' ? 'backdrop' : 'thumb art' }} made with this design, checked against that movie's or show's values. Make them in Overlays, under Thumb art overlays.</p>
    <p v-if="group === 'overlays' && overlayConfigsLoaded && !overlayConfigs.length" class="pef-empty-kind">
      You have no {{ overlayKindName }} overlays yet, so there's nothing to add here.
      <RouterLink :to="{ path: '/overlays', query: { kind: overlayShape } }">Make one in Overlays</RouterLink>, then come back and add it to this design.
    </p>
    <template v-if="group === 'overlays'">
    <PresetOverlayList
      :model-value="shownLists"
      :configs="overlayConfigs"
      :no-below="isCard || isThumb"
      :inherited="view === 'season' && !seasonOverride"
      @update:model-value="setLists"
      @override="overrideSeason"
    />
    <OverlayCheckNote v-if="!isCard && !isThumb && shownLists.ids.length > 1" :ids="shownLists.ids" />
    </template>

    <template v-else-if="group === 'fallback'">
      <p class="pef-note">
        <template v-if="templateId === 'thumbart' || templateId === 'backdrop'">What Batch Edit and automatic sends do when this design's preferred kind of backdrop can't be found.</template>
        <template v-else>What batch, webhook and scheduled renders do when this design's preferred poster or logo can't be found. The manual editor never falls back.</template>
      </p>
      <div class="pef-fallback-summary">
        <strong>What happens with these settings</strong>
        <ul>
          <li v-for="(l, i) in fallbackSummary.lines" :key="i">{{ l }}</li>
        </ul>
        <p v-for="(w, i) in fallbackSummary.warnings" :key="'w' + i" class="pef-fallback-warn">⚠ {{ w }}</p>
      </div>
    </template>
    <div v-if="group !== 'overlays'" class="pef-sections">
      <section v-for="sec in sections" :key="sec.title" class="pef-section">
        <h5 v-if="sec.title" class="pef-section-title">{{ sec.title }}</h5>
        <div class="pef-grid">
          <label v-for="f in sec.fields" :key="f.key" class="pef-field" :class="{ bool: f.type === 'bool' }">
            <span class="pef-label">
              {{ f.label }}
              <span v-if="differsFromSeries(f)" class="pef-season-tag">season</span>
            </span>
            <input v-if="f.type === 'bool'" type="checkbox" :checked="!!valueOf(f)" @change="setValue(f, ($event.target as HTMLInputElement).checked)" />
            <select v-else-if="f.type === 'select'" :value="valueOf(f)" @change="setValue(f, ($event.target as HTMLSelectElement).value)">
              <option v-for="o in f.options" :key="o.value" :value="o.value">{{ o.label }}</option>
            </select>
            <select
              v-else-if="f.type === 'preset'"
              :value="valueOf(f)"
              @change="setValue(f, ($event.target as HTMLSelectElement).value)"
            >
              <option value="">{{ templateId === 'thumbart' || templateId === 'backdrop' ? 'Pick a design' : 'Use the first design' }}</option>
              <option v-for="p in fallbackPresetChoices" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
            </select>
            <span v-else-if="f.type === 'color'" class="pef-color">
              <input type="color" :value="String(valueOf(f) || '#ffffff').slice(0, 7)" @input="setValue(f, ($event.target as HTMLInputElement).value)" />
              <input type="text" :value="valueOf(f)" @change="setValue(f, ($event.target as HTMLInputElement).value)" />
            </span>
            <template v-else-if="f.type === 'font'">
              <input type="text" :list="`pef-fonts-${templateId}-${preset.id}`" :value="valueOf(f)" @change="setValue(f, ($event.target as HTMLInputElement).value)" />
            </template>
            <input
              v-else-if="f.type === 'number' || f.type === 'percent'"
              type="number"
              :min="f.min"
              :max="f.max"
              :step="f.step ?? (f.type === 'percent' ? 0.5 : 1)"
              :value="valueOf(f)"
              @input="setValue(f, ($event.target as HTMLInputElement).value)"
            />
            <input v-else type="text" :value="valueOf(f)" @change="setValue(f, ($event.target as HTMLInputElement).value)" />
            <span v-if="f.help" class="pef-help">{{ f.help }}</span>
          </label>
        </div>
      </section>
    </div>
    <datalist :id="`pef-fonts-${templateId}-${preset.id}`">
      <option v-for="name in fonts" :key="name" :value="name" />
    </datalist>

    <div class="pef-foot">
      <span v-if="dirty" class="pef-dirty">Unsaved changes</span>
      <button type="button" class="pef-btn" :disabled="!dirty || saving" @click="cancel">Cancel</button>
      <button type="button" class="pef-btn primary" :disabled="!dirty || saving" @click="save">{{ saving ? 'Saving…' : 'Save' }}</button>
    </div>

  </div>
</template>

<style scoped>
.pef { display: flex; flex-direction: column; gap: 12px; }
.pef-top { display: flex; flex-wrap: wrap; gap: 8px; justify-content: space-between; }
.pef-switch, .pef-groups { display: flex; flex-wrap: wrap; gap: 4px; }
.pef-switch button, .pef-groups button { padding: 5px 10px; font-size: var(--fs-small); border-radius: 6px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.03); color: var(--text-secondary, #9aa); cursor: pointer; }
.pef-switch button.active, .pef-groups button.active { border-color: var(--accent, #3dd6b7); color: var(--accent, #3dd6b7); background: rgba(61, 214, 183, 0.08); }
.pef-fallback-summary { padding: 10px 12px; border: 1px solid rgba(61, 214, 183, 0.25); border-radius: 10px; background: rgba(61, 214, 183, 0.05); font-size: var(--fs-small); }
.pef-fallback-summary ul { margin: 6px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 3px; }
.pef-fallback-warn { margin: 8px 0 0; color: #f0b429; }
.pef-count { margin-left: 6px; padding: 0 6px; border-radius: 999px; font-size: var(--fs-meta); background: rgba(61, 214, 183, 0.14); color: var(--accent, #3dd6b7); }
.pef-empty-kind { margin: 0; padding: 10px 12px; border: 1px solid rgba(61, 214, 183, 0.25); border-radius: 10px; background: rgba(61, 214, 183, 0.05); font-size: var(--fs-small); }
.pef-empty-kind a { color: var(--accent, #3dd6b7); font-weight: 600; }
.pef-note { margin: 0; font-size: var(--fs-meta); color: var(--text-secondary, #9aa); }
.pef-sections { display: flex; flex-direction: column; gap: 14px; }
.pef-section { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 10px; background: rgba(255, 255, 255, 0.015); }
.pef-section-title { margin: 0; font-size: var(--fs-caption); font-weight: 600; letter-spacing: 0.5px; text-transform: uppercase; color: var(--text-secondary, #9aa); }
.pef-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px 14px; }
.pef-field { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.pef-field.bool { flex-direction: row-reverse; justify-content: flex-end; align-items: center; gap: 8px; }
.pef-label { font-size: var(--fs-meta); color: var(--text-secondary, #9aa); display: flex; align-items: center; gap: 6px; }
.pef-season-tag { padding: 0 6px; border-radius: 999px; font-size: var(--fs-caption); background: rgba(91, 141, 238, 0.18); color: #8fb0ff; }
.pef-field input[type='text'], .pef-field input[type='number'], .pef-field select { width: 100%; min-width: 0; padding: 6px 8px; font-size: var(--fs-body); border-radius: 6px; border: 1px solid var(--border, #2a2f3e); background: var(--input-bg, #1b2030); color: var(--text-primary, #fff); box-sizing: border-box; }
.pef-color { display: flex; gap: 6px; align-items: center; }
.pef-color input[type='color'] { width: 34px; height: 30px; padding: 0; border: none; background: none; flex: none; }
.pef-help { font-size: var(--fs-caption); color: var(--text-secondary, #9aa); }
.pef-foot { display: flex; justify-content: flex-end; align-items: center; gap: 8px; flex-wrap: wrap; }
.pef-dirty { margin-right: auto; font-size: var(--fs-meta); color: #ffa502; }
.pef-btn { padding: 6px 14px; font-size: var(--fs-small); border-radius: 7px; border: 1px solid var(--border, #2a2f3e); background: rgba(255, 255, 255, 0.04); color: var(--text-primary, #fff); cursor: pointer; }
.pef-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.pef-btn.primary { background: var(--accent, #3dd6b7); border-color: var(--accent, #3dd6b7); color: var(--accent-contrast); font-weight: 600; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .pef-switch button.active,
:root[data-theme='light'] .pef-groups button.active { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .pef-fallback-warn { color: color-mix(in srgb, #f0b429 55%, black); }
:root[data-theme='light'] .pef-season-tag { color: var(--text-secondary); }
:root[data-theme='light'] .pef-dirty { color: color-mix(in srgb, #ffa502 55%, black); }
</style>
