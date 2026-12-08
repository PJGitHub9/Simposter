<script setup lang="ts">
// Which poster preset's overlays an import "with overlays" draws (v1.9.14).
// Lists the poster template's presets (Kometa Creator presets make collection
// art, so they're left out); ones without overlays are shown but can't be
// picked. Starts on the library's auto-generate preset when that's usable.
import { computed, onMounted, ref, watch } from 'vue'
import { defaultPosterPreset, getPosterPresets, type OverlayPreset, type PosterPreset } from '@/services/titleWindow'

const props = defineProps<{ autoPreset?: OverlayPreset | null; disabled?: boolean }>()
const model = defineModel<PosterPreset | null>({ default: null })

const list = ref<PosterPreset[]>([])
const loaded = ref(false)
const keyOf = (p: PosterPreset) => `${p.template_id}:${p.preset_id}`
// The library's auto-generate preset, marked in the list.
const autoKey = computed(() => {
  const a = props.autoPreset
  if (!a) return ''
  const m = list.value.find(p => p.template_id === a.template_id && (p.preset_id === a.preset_id || keyOf(p) === a.preset_id))
  return m ? keyOf(m) : ''
})

function pickDefault() {
  if (model.value && list.value.some(p => keyOf(p) === keyOf(model.value!) && p.has_overlays)) return
  model.value = defaultPosterPreset(list.value, props.autoPreset ?? null)
}

onMounted(async () => {
  list.value = await getPosterPresets()
  loaded.value = true
  pickDefault()
})
watch(() => props.autoPreset, pickDefault)

const selected = computed({
  get: () => (model.value ? keyOf(model.value) : ''),
  set: (k: string) => { model.value = list.value.find(p => keyOf(p) === k) || null },
})
</script>

<template>
  <select v-model="selected" class="ops-select" :disabled="disabled || !loaded || !list.some(p => p.has_overlays)"
    aria-label="Preset whose overlays to draw">
    <option v-if="!loaded" value="">Loading presets…</option>
    <option v-else-if="!list.some(p => p.has_overlays)" value="">No preset has overlays</option>
    <option v-for="p in list" :key="keyOf(p)" :value="keyOf(p)" :disabled="!p.has_overlays">
      {{ p.preset_name }}{{ keyOf(p) === autoKey ? ' (library default)' : '' }}{{ p.has_overlays ? '' : ' (no overlays)' }}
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
