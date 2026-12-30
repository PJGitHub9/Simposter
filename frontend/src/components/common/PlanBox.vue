<script setup lang="ts">
// v2.1.21: the one poster plan box, used the same way in Settings → Library groups
// (the library default), in a label/tag rule and in a title's editor. Two
// questions and a fallback:
//   From      MediUX / Simposter design / Server's poster / Don't touch
//   Overlays  beside MediUX or the server's poster (a design brings its own)
//   If missing (MediUX only): Simposter design with a preset, or keep the server's
// Values are plain strings; presets are "template:preset" ids.
import { computed, onMounted, ref } from 'vue'
import { getPosterPresets, overlayChoiceText, type PosterPreset } from '@/services/titleWindow'

export type PlanFrom = '' | 'mediux' | 'design' | 'server' | 'leave'
export type PlanValue = {
  from: PlanFrom
  // '' = none; 'inherit' = the inherited choice; else a preset id
  overlay: string
  // '' = inherited; 'server' = keep the server's; 'design' = the design preset; else a preset id
  missing: string
  // '' = the inherited design preset; else a preset id
  design: string
}

const props = defineProps<{
  value: PlanValue
  presets: { id: string; name?: string }[]
  // A rule or a title can say "same as the library" for From.
  inheritFromLabel?: string
  // "the library's (pj)": the overlay preset a rule or title gets when it names none.
  inheritOverlayLabel?: string
  // "the library's choice (Simposter design with pj)"; unset: no inherited choice (the library itself).
  inheritMissingLabel?: string
  // "the library's design preset (pj)"; unset: a preset must be picked.
  inheritDesignLabel?: string
  // The editor: If missing isn't set per title; this says what applies.
  missingReadOnly?: string
  // The title page: one row per question, each with a line of explanation.
  rows?: boolean
  hints?: { from?: string; overlays?: string; missing?: string }
  // A title following a MediUX set: its own From entry (value 'set').
  setLabel?: string
  // A title's design preset is picked in the designer; this says which applies.
  designReadOnly?: string
  // "If missing" can offer more presets than Overlays (ones without overlays).
  missingPresets?: { id: string; name?: string }[]
  // The designs the inherited choices stand for, and whether the inherited "If
  // missing" keeps the server's: each is offered once, not again by its name.
  inheritDesignId?: string
  inheritOverlayId?: string
  inheritMissing?: string
  // Several titles at once: "If missing" can stay as each title has it (value 'keep').
  keepMissingLabel?: string
  // One line under From that says what the choice does.
  explain?: boolean
  inheritFromHint?: string
  disabled?: boolean
  ariaPrefix?: string
}>()
const emit = defineEmits<{ (e: 'change', value: PlanValue): void }>()

const v = computed(() => props.value)
const name = (id: string) => props.presets.find(p => p.id === id)?.name || id.split(':').pop() || id
const followsSet = computed(() => (v.value.from as string) === 'set')
// What each design draws, so its name in Overlays means something.
const drawn = ref<Record<string, PosterPreset>>({})
onMounted(async () => {
  const list = await getPosterPresets()
  drawn.value = Object.fromEntries(list.map(p => [`${p.template_id || 'uniformlogo'}:${p.preset_id}`, p]))
})
const overlayText = (p: { id: string; name?: string }) => overlayChoiceText({ preset_name: p.name || p.id, overlays: drawn.value[p.id]?.overlays })
const drawsId = computed(() => (v.value.overlay === 'inherit' ? props.inheritOverlayId || '' : v.value.overlay))
const draws = computed(() => (showOverlays.value && drawn.value[drawsId.value]?.overlays) || [])
const showOverlays = computed(() => v.value.from === 'mediux' || v.value.from === 'server' || (followsSet.value && !!v.value.overlay))
const missingList = computed(() => props.missingPresets || props.presets)
const showMissing = computed(() => v.value.from === 'mediux')
// A saved choice always stays in its list.
const designList = computed(() => props.presets.filter(p => p.id !== props.inheritDesignId || p.id === v.value.design))
const overlayList = computed(() => props.presets.filter(p => p.id !== props.inheritOverlayId || p.id === v.value.overlay))
const missingNamed = computed(() => missingList.value.filter(p => !props.inheritDesignId || p.id !== props.inheritDesignId || p.id === v.value.missing))
const offerMissing = (what: string) => props.inheritMissing !== what || v.value.missing === what
const FROM_HINT: Record<string, string> = {
  mediux: 'A finished poster from your highest-ranked MediUX creator.',
  design: 'Simposter makes it from your design.',
  server: "Keeps the poster that's on your server now and draws overlays on it.",
  leave: "Keeps the poster that's on your server now, exactly as it is.",
}
const fromHint = computed(() => !props.explain ? '' : v.value.from ? FROM_HINT[v.value.from] || '' : props.inheritFromHint || '')
const label = (s: string) => `${props.ariaPrefix ? props.ariaPrefix + ' ' : ''}${s}`

function pick(patch: Partial<PlanValue>) {
  emit('change', { ...v.value, ...patch })
}
function onFrom(e: Event) {
  const from = (e.target as HTMLSelectElement).value as PlanFrom
  const patch: Partial<PlanValue> = { from }
  // The server's poster always draws overlays (none is "Don't touch"), so it gets a preset.
  if (from === 'server' && !v.value.overlay) patch.overlay = props.inheritOverlayLabel ? 'inherit' : (props.presets[0]?.id || '')
  emit('change', { ...v.value, ...patch })
}
const sel = (e: Event) => (e.target as HTMLSelectElement).value
// v2.1.22: the full choice on hover, in case a long preset name still doesn't fit.
const overlayTitle = computed(() => v.value.overlay === 'inherit' ? props.inheritOverlayLabel || ''
  : v.value.overlay ? `${name(v.value.overlay)}${draws.value.length ? `: ${draws.value.join(', ')}` : ''}` : 'None')
const missingTitle = computed(() => v.value.missing === 'keep' ? props.keepMissingLabel || '' : !v.value.missing ? props.inheritMissingLabel || ''
  : v.value.missing === 'server' ? "Keep the server's"
  : v.value.missing === 'design' ? `Simposter design: ${props.inheritDesignLabel || ''}`
  : `Simposter design: ${missingList.value.find(p => p.id === v.value.missing)?.name || name(v.value.missing)}`)
</script>

<template>
  <div class="plan-box" :class="{ dim: disabled, 'pb-rows': rows }">
    <div class="pb-row">
      <label class="pb-pair">
        <span class="pb-label">From</span>
        <select class="pb-select" :value="value.from" :disabled="disabled" :aria-label="label('From')" @change="onFrom">
          <option v-if="inheritFromLabel" value="">{{ inheritFromLabel }}</option>
          <option value="mediux" title="Your highest-ranked MediUX creator who has it, upgraded when a better one posts it">MediUX</option>
          <option v-if="setLabel" value="set">{{ setLabel }}</option>
          <option value="design" title="Simposter makes it with a poster design, overlays included">Simposter design</option>
          <option value="server" title="Keep the poster that's on the server (another app's, or one you uploaded) and draw overlays on it">Server's poster + overlays</option>
          <option value="leave" title="Keep the server's poster. Simposter doesn't change it on its own">Don't touch</option>
        </select>
        <span v-if="fromHint" class="pb-note">{{ fromHint }}</span>
        <span v-if="hints?.from" class="pb-note">{{ hints.from }}</span>
      </label>
      <label v-if="showOverlays" class="pb-pair pb-grow">
        <span class="pb-label">Overlays</span>
        <select class="pb-select" :value="value.overlay" :disabled="disabled || followsSet" :aria-label="label('Overlays')"
          :title="overlayTitle" @change="pick({ overlay: sel($event) })">
          <option v-if="value.from === 'mediux'" value="">None</option>
          <option v-if="inheritOverlayLabel" value="inherit">{{ inheritOverlayLabel }}</option>
          <option v-for="p in overlayList" :key="p.id" :value="p.id">{{ overlayText(p) }}</option>
        </select>
        <span v-if="rows && draws.length" class="pb-note">{{ v.overlay === 'inherit' || draws.length > 2 ? `Draws ${draws.join(', ')}. ` : '' }}<router-link class="pb-link" :to="{ path: '/designs/designs', query: { open: drawsId } }">Edit overlays</router-link></span>
        <span v-if="hints?.overlays" class="pb-note">{{ hints.overlays }}</span>
      </label>
      <label v-else-if="value.from === 'design'" class="pb-pair pb-grow">
        <span class="pb-label">Design</span>
        <span v-if="designReadOnly" class="pb-text">{{ designReadOnly }}</span>
        <select v-else class="pb-select" :value="value.design" :disabled="disabled" :aria-label="label('Design')"
          :title="value.design ? name(value.design) : inheritDesignLabel" @change="pick({ design: sel($event) })">
          <option v-if="inheritDesignLabel" value="">{{ inheritDesignLabel }}</option>
          <option v-else value="" disabled>Pick a design</option>
          <option v-for="p in designList" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </label>
    </div>
    <div v-if="showMissing" class="pb-row pb-sub">
      <span class="pb-label pb-missing-label" title="What a title gets while none of your ranked MediUX creators has the piece, and for pieces a followed set doesn't have">If missing</span>
      <span v-if="missingReadOnly" class="pb-text">{{ missingReadOnly }}</span>
      <select v-else class="pb-select pb-wide" :value="value.missing" :title="missingTitle" :disabled="disabled" :aria-label="label('If missing')"
        @change="pick({ missing: sel($event) })">
        <option v-if="keepMissingLabel" value="keep">{{ keepMissingLabel }}</option>
        <option v-if="inheritMissingLabel" value="">{{ inheritMissingLabel }}</option>
        <option v-if="offerMissing('server')" value="server">Keep the server's</option>
        <option v-if="(inheritDesignLabel && offerMissing('design')) || value.missing === 'design'" value="design">Simposter design: {{ inheritDesignLabel || 'no design set' }}</option>
        <option v-for="p in missingNamed" :key="p.id" :value="p.id">Simposter design: {{ p.name || p.id }}</option>
      </select>
      <span v-if="hints?.missing" class="pb-note">{{ hints.missing }}</span>
    </div>
    <p v-if="!explain && value.from === 'leave'" class="pb-hint">Simposter leaves this poster as it is. A poster you send from the editor still replaces it.</p>
    <p v-else-if="!explain && value.from === 'server' && value.overlay && !rows" class="pb-hint">Overlays from {{ value.overlay === 'inherit' ? inheritOverlayLabel : name(value.overlay) }} are drawn on the server's poster, and again whenever another app changes it.</p>
  </div>
</template>

<style scoped>
.plan-box { display: flex; flex-direction: column; gap: 6px; }
.plan-box.dim { opacity: 0.6; }
/* v2.1.22: label + box pairs that wrap, so Overlays grows to fit preset names
   and drops under From when the row is too narrow. */
.pb-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; }
.pb-pair { display: flex; align-items: center; gap: 8px; min-width: 0; max-width: 100%; }
.pb-grow { flex: 1 1 15rem; }
.pb-grow .pb-select { flex: 1 1 auto; }
.pb-sub { flex-wrap: nowrap; padding-left: 14px; border-left: 2px solid var(--border); margin-left: 4px; gap: 8px; }
.pb-sub .pb-select { flex: 1 1 auto; }
.pb-label { font-size: var(--fs-small); color: var(--text-secondary, inherit); white-space: nowrap; }
.pb-select {
  min-width: 9rem; max-width: 100%; field-sizing: content;
  padding: 5px 8px; border-radius: 8px; border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04); color: inherit; font-size: var(--fs-small);
}
.pb-text { font-size: var(--fs-small); }
.pb-hint { margin: 0; font-size: var(--fs-small); color: var(--text-secondary, inherit); }
/* Rows (the title page): label column, then the box with its explanation under it. */
.pb-note { font-size: var(--fs-meta); color: var(--text-secondary); }
.pb-rows { gap: 0; }
.pb-rows .pb-row { flex-direction: column; align-items: stretch; gap: 0; }
.pb-rows .pb-pair, .pb-rows .pb-sub { display: grid; grid-template-columns: 110px minmax(0, 1fr); align-items: center; gap: 4px 12px; padding: var(--space-3) 0; border: 0; border-bottom: 1px solid var(--border); margin: 0; flex: none; }
.pb-rows .pb-select { width: 100%; max-width: 420px; min-width: 0; min-height: 36px; }
.pb-rows .pb-note { grid-column: 2; }
.pb-rows .pb-hint { padding-top: var(--space-3); }
/* Phones: each pair on its own line, Overlays (or Preset) under From. */
@media (max-width: 640px) {
  .pb-pair, .pb-grow { flex: 1 1 100%; }
  .pb-pair .pb-select { flex: 1 1 auto; min-width: 0; }
  .pb-sub { flex-wrap: wrap; }
  .pb-rows .pb-pair, .pb-rows .pb-sub { grid-template-columns: minmax(0, 1fr); }
  .pb-rows .pb-note { grid-column: 1; }
  .pb-rows .pb-select { max-width: none; min-height: 44px; }
}
.pb-link { color: var(--accent); text-decoration: underline; }
</style>
