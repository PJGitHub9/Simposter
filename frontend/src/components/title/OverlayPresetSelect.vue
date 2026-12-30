<script setup lang="ts">
// Which poster preset's overlays an import "with overlays" draws (v1.9.14).
// Lists the poster template's presets (Kometa Creator presets make collection
// art, so they're left out); ones without overlays are shown but can't be
// picked. Starts on the library's design preset when that's usable.
import { computed, onMounted, ref, watch } from 'vue'
import { defaultPosterPreset, getPosterPresets, overlayChoiceText, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'

// noDefault (the Poster plan card, v1.9.44): show what the title uses now,
// even a preset outside this list, and never fill one in by itself.
const props = defineProps<{ autoPreset?: OverlayPreset | null; disabled?: boolean; noDefault?: boolean }>()
const model = defineModel<PosterPreset | null>({ default: null })
// v-model:on: adds "None" to the list; the design stays remembered while it's off.
const on = defineModel<boolean | undefined>('on', { default: undefined })
// Fired only when the user picks one (not when the default is filled in).
const emit = defineEmits<{ (e: 'picked', p: PosterPreset | null): void }>()

const list = ref<PosterPreset[]>([])
const loaded = ref(false)
const keyOf = (p: PosterPreset) => `${p.template_id}:${p.preset_id}`
// The library's design preset, marked in the list.
const autoKey = computed(() => {
  const a = props.autoPreset
  if (!a) return ''
  const m = list.value.find(p => p.template_id === a.template_id && (p.preset_id === a.preset_id || keyOf(p) === a.preset_id))
  return m ? keyOf(m) : ''
})

function pickDefault() {
  if (props.noDefault) return
  if (model.value && list.value.some(p => keyOf(p) === keyOf(model.value!) && p.has_overlays)) return
  model.value = defaultPosterPreset(list.value, props.autoPreset ?? null)
}

onMounted(async () => {
  list.value = await getPosterPresets()
  loaded.value = true
  pickDefault()
})
watch(() => props.autoPreset, pickDefault)

// The current preset when the list doesn't have it (a Kometa Creator preset, say).
const extra = computed(() => {
  const m = model.value
  return m && !list.value.some(p => keyOf(p) === keyOf(m)) ? m : null
})

const selected = computed({
  get: () => (on.value !== false && model.value ? keyOf(model.value) : ''),
  set: (k: string) => { if (on.value !== undefined) on.value = !!k; if (!k && on.value !== undefined) return; model.value = list.value.find(p => keyOf(p) === k) || (extra.value && keyOf(extra.value) === k ? extra.value : null) },
})
</script>

<template>
  <select v-model="selected" class="ops-select" :disabled="disabled || !loaded || !list.some(p => p.has_overlays)"
    aria-label="Design whose overlays to draw" @change="emit('picked', model)">
    <option v-if="!loaded" value="">Loading designs…</option>
    <option v-else-if="!list.some(p => p.has_overlays)" value="">No design has overlays</option>
    <option v-else-if="noDefault && !model" value="" disabled>Pick a design</option>
    <option v-if="on !== undefined && loaded && list.some(p => p.has_overlays)" value="">None</option>
    <option v-if="extra" :value="keyOf(extra)">{{ extra.preset_name }}</option>
    <option v-for="p in list" :key="keyOf(p)" :value="keyOf(p)" :disabled="!p.has_overlays">
      {{ overlayChoiceText(p) }}{{ keyOf(p) === autoKey ? ' (library default)' : '' }}{{ p.has_overlays ? '' : ' (no overlays)' }}
    </option>
  </select>
</template>

<style scoped>
.ops-select {
  height: 36px; padding: 0 28px 0 10px; border-radius: 8px; max-width: 240px;
  border: 1px solid var(--border); background-color: transparent; color: var(--text-primary);
  font-size: var(--fs-small);
}
.ops-select:disabled { opacity: 0.5; }
</style>
