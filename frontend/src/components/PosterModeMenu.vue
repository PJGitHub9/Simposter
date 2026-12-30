<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getPosterPresets, overlayChoiceText, type PosterPreset } from '@/services/titleWindow'
import { MODE_HELP, MODE_LABELS, setPosterModes, type ModeItem, type PosterMode } from '@/services/posterModes'
import { confirmDialog } from '@/composables/useConfirm'

const props = defineProps<{
  groupId: string
  mediaType: 'movie' | 'tv'
  items: ModeItem[]
  disabled?: boolean
  // The editor: MediUX first waits for its Apply button instead of starting at once.
  waitForApply?: boolean
  // v2.1.19 (List view): ask once, then make the Simposter design posters now too
  // (the other plans start on their own as soon as they apply).
  sendNow?: boolean
  // v2.1.21 (Batch Edit): the page's Make posters / Process button sends Simposter design posters,
  // so the message says so instead of sending them twice.
  runSends?: boolean
}>()

const emit = defineEmits<{
  (e: 'changed', mode: PosterMode | null, updated: number): void
}>()

const busy = ref(false)
const message = ref('')
const choice = ref('')
// v2.3.0-beta.10: the plan and its overlays are picked first; Set plan saves both.
const designs = ref<PosterPreset[]>([])
onMounted(() => { void getPosterPresets().then(l => { designs.value = l.filter(p => p.has_overlays) }) })
const overlay = ref('')
// MediUX and the server's poster + overlays start as soon as they are set.
const starts = computed(() => withOverlays.value || choice.value === 'mediux')
const withOverlays = computed(() => choice.value === 'mediux_overlay' || choice.value === 'overlay_only')

async function apply() {
  const value = choice.value
  if (!value) return
  const mode = value === 'rules' ? null : (value as PosterMode)
  const [template_id = 'uniformlogo', ...rest] = overlay.value.split(':')
  const picks = withOverlays.value && overlay.value ? { overlay_template_id: template_id, overlay_preset_id: rest.join(':') } : {}
  // What was picked when the menu was used; the selection can change while asking.
  const { groupId, mediaType } = props
  const items = [...props.items]
  if (props.sendNow) {
    const what = mode ? `"${MODE_LABELS[mode]}"` : 'their tag rules or the library default'
    const ok = await confirmDialog({
      title: 'Change the poster plan and send now?',
      message: `Set to ${what} and send the posters now.`,
      confirmLabel: 'Send',
      impact: { titles: items.length },
    })
    if (!ok) return
  }
  busy.value = true
  message.value = ''
  try {
    const updated = await setPosterModes(groupId, mediaType, items, mode, !!props.waitForApply, !!props.sendNow, picks)
    choice.value = ''
    overlay.value = ''
    const n = `${updated} title${updated === 1 ? '' : 's'} updated`
    message.value = !updated ? 'Nothing to change'
      : props.sendNow ? `${n}, sending now`
      : props.runSends && (mode === 'full' || mode === null) ? `${n}. Make posters (or Process) sends the Simposter design posters; the other plans start on their own.`
      : props.runSends ? `${n}. This plan starts on its own, so there's no need to press Make posters for it.`
      : n
    emit('changed', mode, updated)
  } catch {
    message.value = 'Could not set the plan'
  } finally {
    busy.value = false
    setTimeout(() => { message.value = '' }, props.runSends ? 8000 : 3000)
  }
}
</script>

<template>
  <span class="mode-menu">
    <select aria-label="Set poster plan" v-model="choice" class="mode-select" :disabled="disabled || busy || !items.length">
      <option value="">Set poster plan...</option>
      <option value="mediux_overlay" :title="MODE_HELP.mediux_overlay">{{ MODE_LABELS.mediux_overlay }}</option>
      <option value="full" :title="MODE_HELP.full">{{ MODE_LABELS.full }}</option>
      <option value="overlay_only" :title="MODE_HELP.overlay_only">{{ MODE_LABELS.overlay_only }}</option>
      <option value="leave_alone" :title="MODE_HELP.leave_alone">{{ MODE_LABELS.leave_alone }}</option>
      <option value="mediux" :title="MODE_HELP.mediux">{{ MODE_LABELS.mediux }}</option>
      <option disabled>──────────</option>
      <option value="rules">Back to rules (tag rule or library default)</option>
    </select>
    <select v-if="withOverlays" v-model="overlay" aria-label="Overlays for these titles" class="mode-select" :disabled="disabled || busy">
      <option value="">Overlays: each title's own (rule or library)</option>
      <option v-for="p in designs" :key="`${p.template_id}:${p.preset_id}`" :value="`${p.template_id || 'uniformlogo'}:${p.preset_id}`">Overlays: {{ overlayChoiceText(p) }}</option>
    </select>
    <template v-if="choice">
      <button type="button" class="btn-small mode-go" :disabled="disabled || busy || !items.length" @click="apply">{{ starts ? 'Set plan and send' : 'Set plan' }} ({{ items.length }})</button>
      <button type="button" class="btn-small" :disabled="busy" @click="choice = ''; overlay = ''">Cancel</button>
    </template>
    <span v-if="message" class="mode-msg">{{ message }}</span>
  </span>
</template>

<style scoped>
.mode-menu {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.mode-select {
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: inherit;
  font-size: var(--fs-small);
}

.mode-select:disabled {
  opacity: 0.5;
}

.btn-small { padding: 6px 12px; border-radius: 8px; border: 1px solid var(--border); background: transparent; color: inherit; font-size: var(--fs-small); cursor: pointer; }
.btn-small:disabled { opacity: 0.5; cursor: default; }
.mode-go { background: var(--accent); border-color: var(--accent); color: var(--accent-contrast); font-weight: 600; }

.mode-msg {
  font-size: var(--fs-meta);
  color: var(--muted);
}
</style>
