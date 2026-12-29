<script setup lang="ts">
// v2.1.21: the one poster plan box, used the same way in Settings → Libraries
// (the library default), in a label/tag rule and in a title's editor. Two
// questions and a fallback:
//   From      MediUX / Simposter design / Server's poster / Don't touch
//   Overlays  beside MediUX or the server's poster (a design brings its own)
//   If missing (MediUX only): Simposter design with a preset, or keep the server's
// Values are plain strings; presets are "template:preset" ids.
import { computed } from 'vue'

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
  disabled?: boolean
  ariaPrefix?: string
}>()
const emit = defineEmits<{ (e: 'change', value: PlanValue): void }>()

const v = computed(() => props.value)
const name = (id: string) => props.presets.find(p => p.id === id)?.name || id.split(':').pop() || id
const showOverlays = computed(() => v.value.from === 'mediux' || v.value.from === 'server')
const showMissing = computed(() => v.value.from === 'mediux')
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
</script>

<template>
  <div class="plan-box" :class="{ dim: disabled }">
    <div class="pb-row">
      <span class="pb-label">From</span>
      <select class="pb-select" :value="value.from" :disabled="disabled" :aria-label="label('From')" @change="onFrom">
        <option v-if="inheritFromLabel" value="">{{ inheritFromLabel }}</option>
        <option value="mediux" title="Your highest-ranked MediUX creator who has it, upgraded when a better one posts it">MediUX</option>
        <option value="design" title="Simposter makes it with a poster preset, overlays included">Simposter design</option>
        <option value="server" title="Keep the poster that's on the server (another app's, or one you uploaded) and draw overlays on it">Server's poster</option>
        <option value="leave" title="Keep the server's poster. Simposter doesn't change it on its own">Don't touch</option>
      </select>
      <template v-if="showOverlays">
        <span class="pb-label pb-label-2">Overlays</span>
        <select class="pb-select" :value="value.overlay" :disabled="disabled" :aria-label="label('Overlays')"
          @change="pick({ overlay: sel($event) })">
          <option v-if="value.from === 'mediux'" value="">None</option>
          <option v-if="inheritOverlayLabel" value="inherit">{{ inheritOverlayLabel }}</option>
          <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </template>
      <template v-else-if="value.from === 'design'">
        <span class="pb-label pb-label-2">Preset</span>
        <select class="pb-select" :value="value.design" :disabled="disabled" :aria-label="label('Design preset')"
          @change="pick({ design: sel($event) })">
          <option v-if="inheritDesignLabel" value="">{{ inheritDesignLabel }}</option>
          <option v-else value="" disabled>Pick a preset</option>
          <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </template>
    </div>
    <div v-if="showMissing" class="pb-row pb-sub">
      <span class="pb-label" title="What a title gets while none of your ranked MediUX creators has the piece, and for pieces a followed set doesn't have">If missing</span>
      <span v-if="missingReadOnly" class="pb-text">{{ missingReadOnly }}</span>
      <select v-else class="pb-select pb-wide" :value="value.missing" :disabled="disabled" :aria-label="label('If missing')"
        @change="pick({ missing: sel($event) })">
        <option v-if="inheritMissingLabel" value="">{{ inheritMissingLabel }}</option>
        <option value="server">Keep the server's</option>
        <option v-if="inheritDesignLabel" value="design">Simposter design: {{ inheritDesignLabel }}</option>
        <option v-for="p in presets" :key="p.id" :value="p.id">Simposter design: {{ p.name || p.id }}</option>
      </select>
    </div>
    <p v-if="value.from === 'leave'" class="pb-hint">Simposter leaves this poster as it is. A poster you send from the editor still replaces it.</p>
    <p v-else-if="value.from === 'server' && value.overlay" class="pb-hint">Overlays from {{ value.overlay === 'inherit' ? inheritOverlayLabel : name(value.overlay) }} are drawn on the server's poster, and again whenever another app changes it.</p>
  </div>
</template>

<style scoped>
.plan-box { display: flex; flex-direction: column; gap: 6px; }
.plan-box.dim { opacity: 0.6; }
.pb-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto minmax(0, 1fr); gap: 6px 10px; align-items: center; }
.pb-sub { grid-template-columns: auto minmax(0, 1fr); padding-left: 14px; border-left: 2px solid var(--border); margin-left: 4px; }
.pb-label { font-size: var(--fs-small); color: var(--text-secondary, inherit); white-space: nowrap; }
.pb-select { min-width: 0; width: 100%; padding: 5px 8px; border-radius: 8px; border: 1px solid var(--border); background: rgba(255, 255, 255, 0.04); color: inherit; font-size: var(--fs-small); }
.pb-text { font-size: var(--fs-small); }
.pb-hint { margin: 0; font-size: var(--fs-small); color: var(--text-secondary, inherit); }
/* Phones: Overlays (or Preset) goes under From. */
@media (max-width: 640px) {
  .pb-row { grid-template-columns: auto minmax(0, 1fr); }
}
</style>
