<script setup lang="ts">
import { ref } from 'vue'
import { MODE_HELP, MODE_LABELS, setPosterModes, type ModeItem, type PosterMode } from '@/services/posterModes'

const props = defineProps<{
  groupId: string
  mediaType: 'movie' | 'tv'
  items: ModeItem[]
  disabled?: boolean
  // The editor: MediUX first waits for its Apply button instead of starting at once.
  waitForApply?: boolean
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
  busy.value = true
  message.value = ''
  try {
    const updated = await setPosterModes(props.groupId, props.mediaType, props.items, mode, !!props.waitForApply)
    message.value = updated ? `${updated} title${updated === 1 ? '' : 's'} updated` : 'Nothing to change'
    emit('changed', mode, updated)
  } catch {
    message.value = 'Could not set the plan'
  } finally {
    busy.value = false
    setTimeout(() => { message.value = '' }, 3000)
  }
}
</script>

<template>
  <span class="mode-menu">
    <select aria-label="Set poster plan" v-model="choice" class="mode-select" :disabled="disabled || busy || !items.length" @change="apply">
      <option value="">Set poster plan...</option>
      <optgroup label="Simposter makes it">
        <option value="full" :title="MODE_HELP.full">{{ MODE_LABELS.full }}</option>
      </optgroup>
      <optgroup label="From MediUX (best creator)">
        <option value="mediux" :title="MODE_HELP.mediux">{{ MODE_LABELS.mediux }}</option>
        <option value="mediux_overlay" :title="MODE_HELP.mediux_overlay">{{ MODE_LABELS.mediux_overlay }}</option>
      </optgroup>
      <optgroup label="Keep the server's poster">
        <option value="leave_alone" :title="MODE_HELP.leave_alone">{{ MODE_LABELS.leave_alone }}</option>
        <option value="overlay_only" :title="MODE_HELP.overlay_only">{{ MODE_LABELS.overlay_only }}</option>
      </optgroup>
      <option value="rules">Use library rules</option>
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
