<script setup lang="ts">
import { computed, ref } from 'vue'
import { useBottomBar } from '@/composables/useBottomBar'
// v1.9.110: a bar that stays at the bottom of Batch Edit once titles are
// picked: the count, the preset, and Process, so the settings at the top
// never need scrolling back to.
const props = defineProps<{
  count: number
  total: number
  noun: string
  mode: 'create' | 'mediux' | 'cards'
  presetName?: string
  canProcess: boolean
  processing: boolean
  progress?: string
  // v1.9.131: Import from MediUX runs from here (MediuxBatchApply's choices).
  importSummary?: string
  canImport?: boolean
  hasResults?: boolean
}>()
const emit = defineEmits<{
  (e: 'process'): void
  (e: 'select-all'): void
  (e: 'clear'): void
  (e: 'settings'): void
  (e: 'guide'): void
}>()
// "1 TV show", not "1 TV shows".
const countNoun = computed(() => props.count === 1 ? props.noun.replace(/s$/, '') : props.noun)
const bar = ref<HTMLElement | null>(null)
useBottomBar(bar)
</script>

<template>
  <div v-if="count > 0 || processing" ref="bar" class="batch-bar" role="region" aria-label="Selected titles">
    <strong class="bb-count" v-flash:pop="count">{{ count }} selected</strong>
    <button v-if="count < total" type="button" class="bb-link" @click="emit('select-all')">Select all {{ total }}</button>
    <button type="button" class="bb-link muted" @click="emit('clear')">Clear</button>
    <span class="bb-sep" aria-hidden="true"></span>
    <template v-if="mode === 'create'">
      <span class="bb-preset">Design: <b>{{ presetName || 'none picked' }}</b></span>
      <button type="button" class="bb-ghost" @click="emit('settings')">Change settings</button>
      <button type="button" class="bb-primary" :class="{ busy: processing }" :disabled="!canProcess" :title="processing ? progress : undefined" @click="emit('process')">
        {{ processing ? (progress || 'Processing…') : `Make posters for ${count} ${countNoun}` }}
      </button>
    </template>
    <template v-else-if="mode === 'cards'">
      <span class="bb-preset">Pick what to do with their title cards at the top.</span>
      <button type="button" class="bb-primary" @click="emit('settings')">Go to title cards</button>
    </template>
    <template v-else>
      <span class="bb-preset bb-choices" :title="importSummary">{{ importSummary }}</span>
      <button type="button" class="bb-ghost" :disabled="processing" @click="emit('guide')">Walk me through it</button>
      <button v-if="hasResults && !processing" type="button" class="bb-ghost" @click="emit('settings')">See results</button>
      <button type="button" class="bb-primary" :class="{ busy: processing }" :disabled="!canImport || processing" :title="processing ? progress : undefined" @click="emit('process')">
        {{ processing ? (progress || 'Importing…') : `Import for ${count} ${countNoun}` }}
      </button>
    </template>
  </div>
</template>

<style scoped>
.batch-bar {
  position: sticky;
  bottom: 12px;
  z-index: 20;
  margin: 12px 0 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
  padding: 10px 14px;
  border-radius: 12px;
  background: var(--surface, #1a2438);
  border: 1px solid rgba(61, 214, 183, 0.4);
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.45);
}
.bb-count { display: inline-block; font-size: var(--fs-body); }
.bb-link { padding: 0; border: 0; background: none; color: var(--accent); font-size: var(--fs-small); cursor: pointer; }
.bb-link.muted { color: var(--text-secondary); }
.bb-sep { width: 1px; height: 22px; background: var(--border); }
.bb-preset { font-size: var(--fs-small); color: var(--text-secondary); }
.bb-preset b { color: var(--text-primary); font-weight: 600; }
.bb-ghost { padding: 7px 12px; border-radius: 8px; border: 1px solid var(--border); background: none; color: var(--text-primary); font-size: var(--fs-small); cursor: pointer; }
.bb-ghost:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.bb-ghost:disabled { opacity: 0.45; cursor: not-allowed; }
.bb-choices { min-width: 0; flex: 1 1 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bb-primary { margin-left: auto; padding: 9px 18px; border-radius: 8px; border: 0; background: var(--accent); color: var(--accent-contrast); font-size: var(--fs-small); font-weight: 700; cursor: pointer; }
.bb-primary:disabled { opacity: 0.45; cursor: not-allowed; }
/* v1.9.134: while it runs, the button shows the progress line, so keep it to one line. */
.bb-primary.busy { position: relative; overflow: hidden; max-width: min(460px, 100%); white-space: nowrap; text-overflow: ellipsis; }
.bb-primary.busy:disabled { opacity: 0.85; cursor: progress; }
/* Below 1200px the preview becomes a sheet fixed to the bottom; the bar sits
   fixed under it (the views move the sheet up). */
@media (max-width: 1200px) {
  .batch-bar { position: fixed; left: 12px; right: 12px; bottom: 10px; z-index: 60; margin: 0; }
}
@media (max-width: 600px) {
  .batch-bar { left: 8px; right: 8px; bottom: 8px; gap: 8px 10px; }
  .bb-sep, .bb-ghost { display: none; }
  .bb-primary { flex: 1 1 100%; margin-left: 0; }
}
:root[data-theme='light'] .batch-bar { background: #fff; }
</style>
