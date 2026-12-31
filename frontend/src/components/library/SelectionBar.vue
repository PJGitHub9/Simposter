<script setup lang="ts">
// The bar that stays at the bottom while titles are ticked.
import { computed, ref } from 'vue'
import { useBottomBar } from '@/composables/useBottomBar'
import UiButton from '@/components/ui/UiButton.vue'
import { MODE_HELP, MODE_LABELS, type PosterMode } from '@/services/posterModes'
import type { BrowserItem, LibraryBrowser } from './useLibraryBrowser'

const props = defineProps<{ browser: LibraryBrowser; shown: BrowserItem[] }>()
const b = props.browser
// The activity pill moves up above this bar instead of covering Preview and send.
const bar = ref<HTMLElement | null>(null)
useBottomBar(bar)

const items = computed(() => b.pickedItems.value)
const count = computed(() => items.value.length)
const missing = computed(() => items.value.filter(it => b.rows.value[it.key]?.overlays?.missing).length)
const conflicts = computed(() => items.value.filter(it => b.rows.value[it.key]?.conflict).length)
const allShown = computed(() => props.shown.length > 0 && props.shown.every(it => b.picked.value.has(it.key)))
const off = computed(() => b.busy.value || !b.groupId.value || !count.value)

const choice = ref('')
function setPlan() {
  const v = choice.value
  choice.value = ''
  if (v) b.ask('set-plan', items.value, v === 'rules' ? null : (v as PosterMode))
}
const MODES: PosterMode[] = ['full', 'mediux', 'mediux_overlay', 'leave_alone', 'overlay_only']
</script>

<template>
  <div v-if="count || b.selecting.value" ref="bar" class="sel-bar" role="toolbar" aria-label="Selected titles">
    <strong class="sel-n" role="status">{{ count }} selected</strong>
    <UiButton v-if="!allShown" variant="ghost" size="sm" @click="b.setPicked(shown.map(i => i.key), true)">Select all {{ shown.length }}</UiButton>
    <select v-model="choice" class="sel-plan" :disabled="off" aria-label="Set the poster plan of the selected titles" @change="setPlan">
      <option value="">Set plan (optional)</option>
      <option v-for="m in MODES" :key="m" :value="m" :title="MODE_HELP[m]">{{ MODE_LABELS[m] }}</option>
      <option value="rules">Back to rules</option>
    </select>
    <UiButton v-if="missing" size="sm" :disabled="off" title="Send the selected titles that are missing overlays again" @click="b.ask('fix-overlays', items)">
      Fix overlays ({{ missing }})
    </UiButton>
    <UiButton size="sm" :disabled="off" title="Check the overlays on these posters again" @click="b.ask('recheck', items)">Check overlays</UiButton>
    <UiButton v-if="missing" size="sm" :disabled="off" title="Stop flagging them until their plan changes. Sends nothing" @click="b.quiet('overlays-fine', items)">Ignore missing overlays</UiButton>
    <UiButton v-if="conflicts" size="sm" :disabled="off" title="Keep the posters you sent by hand. Sends nothing" @click="b.quiet('keep-mine', items)">
      Keep mine ({{ conflicts }})
    </UiButton>
    <UiButton class="sel-send" variant="primary" size="sm" :disabled="off" title="Uses the plan each title already has. Shows what would change first" @click="b.ask('send', items)">Preview and send</UiButton>
    <UiButton variant="ghost" size="sm" @click="b.clearPicked()">Clear</UiButton>
    <span v-if="!b.groupId.value && b.loaded.value" class="sel-note">Pick a library to act on these.</span>
  </div>
</template>

<style scoped>
.sel-bar {
  position: sticky; bottom: var(--space-3); z-index: 20; align-self: center; max-width: 100%;
  display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: var(--space-2);
  padding: var(--space-2) var(--space-3); border-radius: var(--radius-lg);
  background: var(--surface-soft); border: 1px solid var(--border); box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
}
.sel-n { font-size: var(--fs-small); color: var(--text-primary); }
.sel-note { font-size: var(--fs-meta); color: var(--text-secondary); }
.sel-plan {
  height: 28px; max-width: 160px; padding: 0 6px; border-radius: var(--radius-md); font-size: var(--fs-small);
  border: 1px solid var(--border); background: var(--surface); color: var(--text-primary);
}
.sel-plan:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
@media (pointer: coarse) { .sel-plan { height: 44px; } }
/* Phones: one row that scrolls sideways, so the bar stays low. */
@media (max-width: 640px) {
  .sel-bar { align-self: stretch; flex-wrap: nowrap; justify-content: flex-start; overflow-x: auto; bottom: var(--space-2); }
  .sel-bar > * { flex: none; }
  .sel-bar .sel-send { order: -2; }
  .sel-bar .sel-plan { order: -1; }
}
</style>
