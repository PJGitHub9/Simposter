<script setup lang="ts">
import { ref } from 'vue'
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

async function apply() {
  const value = choice.value
  if (!value) return
  const mode = value === 'rules' ? null : (value as PosterMode)
  choice.value = ''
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
    const updated = await setPosterModes(groupId, mediaType, items, mode, !!props.waitForApply, !!props.sendNow)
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
    <select aria-label="Set poster plan" v-model="choice" class="mode-select" :disabled="disabled || busy || !items.length" @change="apply">
      <option value="">Set poster plan...</option>
      <option value="mediux_overlay" :title="MODE_HELP.mediux_overlay">{{ MODE_LABELS.mediux_overlay }}</option>
      <option value="full" :title="MODE_HELP.full">{{ MODE_LABELS.full }}</option>
      <option value="overlay_only" :title="MODE_HELP.overlay_only">{{ MODE_LABELS.overlay_only }}</option>
      <option value="leave_alone" :title="MODE_HELP.leave_alone">{{ MODE_LABELS.leave_alone }}</option>
      <option value="mediux" :title="MODE_HELP.mediux">{{ MODE_LABELS.mediux }}</option>
      <option disabled>──────────</option>
      <option value="rules">Back to rules (tag rule or library default)</option>
    </select>
    <span v-if="message" class="mode-msg">{{ message }}</span>
  </span>
</template>

<style scoped>
.mode-menu {
  display: inline-flex;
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

.mode-msg {
  font-size: var(--fs-meta);
  color: var(--muted);
}
</style>
