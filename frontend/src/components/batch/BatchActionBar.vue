<script setup lang="ts">
import { computed, ref } from 'vue'
import { useBottomBar } from '@/composables/useBottomBar'
// The bar at the bottom of Batch Edit: how many titles, what they get, and the
// button that does it, for all three jobs. Options opens the sheet on narrow screens.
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
  /** What is missing before posters can be made: "Pick a design first." */
  needs?: string
  /** Title cards (TitleCardBatch). */
  cards?: { canRun: boolean; label: string; design: string } | null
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
const ready = computed(() => props.mode === 'create' ? props.canProcess : props.mode === 'cards' ? !!props.cards?.canRun : !!props.canImport)
const label = computed(() => props.mode === 'create' ? `Make posters for ${props.count} ${countNoun.value}`
  : props.mode === 'cards' ? (props.cards?.label || 'Make title cards') : `Import for ${props.count} ${countNoun.value}`)
const said = computed(() => props.mode === 'mediux' ? (props.importSummary || '')
  : `Design: ${(props.mode === 'cards' ? props.cards?.design : props.presetName) || 'none picked'}`)
const need = computed(() => props.processing ? '' : props.mode === 'create' ? (props.needs || '') : props.mode === 'cards' && !props.cards?.design ? 'Pick a title card design first.' : '')
const bar = ref<HTMLElement | null>(null)
useBottomBar(bar)
</script>

<template>
  <div ref="bar" class="batch-bar" role="region" aria-label="Selected titles">
    <template v-if="!count && !processing">
      <span class="bb-hint">Tick {{ noun }} to start.</span>
      <button v-if="total" type="button" class="bb-link" @click="emit('select-all')">Select all {{ total }}</button>
    </template>
    <template v-else>
      <strong class="bb-count" v-flash:pop="count">{{ count }} selected</strong>
      <button v-if="count < total" type="button" class="bb-link" @click="emit('select-all')">Select all {{ total }}</button>
      <button type="button" class="bb-link muted" @click="emit('clear')">Clear</button>
      <span class="bb-sep" aria-hidden="true"></span>
      <span class="bb-preset bb-choices" :class="{ need: need }" :title="said">{{ need || said }}</span>
    </template>
    <span class="bb-end">
      <button type="button" class="bb-ghost bb-options" @click="emit('settings')">Options</button>
      <button v-if="mode === 'mediux' && count" type="button" class="bb-ghost" :disabled="processing" @click="emit('guide')">Walk me through it</button>
      <button v-if="mode === 'mediux' && hasResults && !processing" type="button" class="bb-ghost bb-options" @click="emit('settings')">See results</button>
      <button v-if="count || processing" type="button" class="bb-primary" :class="{ busy: processing }" :disabled="!ready || processing" :title="processing ? progress : undefined" @click="emit('process')">
        {{ processing ? (progress || 'Working…') : label }}
      </button>
    </span>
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
.bb-preset.need { color: var(--warning, #fbbf24); }
.bb-hint { font-size: var(--fs-body); color: var(--text-secondary); }
.bb-end { display: flex; align-items: center; gap: 10px; margin-left: auto; min-width: 0; }
@media (min-width: 1201px) { .bb-options { display: none; } }
.bb-ghost { padding: 7px 12px; border-radius: 8px; border: 1px solid var(--border); background: none; color: var(--text-primary); font-size: var(--fs-small); cursor: pointer; }
.bb-ghost:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.bb-ghost:disabled { opacity: 0.45; cursor: not-allowed; }
.bb-choices { min-width: 0; flex: 1 1 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bb-primary { padding: 9px 18px; border-radius: 8px; border: 0; background: var(--accent); color: var(--accent-contrast); font-size: var(--fs-small); font-weight: 700; cursor: pointer; }
.bb-primary:disabled { opacity: 0.45; cursor: not-allowed; }
/* v1.9.134: while it runs, the button shows the progress line, so keep it to one line. */
.bb-primary.busy { position: relative; overflow: hidden; max-width: min(460px, 100%); white-space: nowrap; text-overflow: ellipsis; }
.bb-primary.busy:disabled { opacity: 0.85; cursor: progress; }
/* Below 1200px the options are a sheet over the page; the bar stays on top of it. */
@media (max-width: 1200px) {
  .batch-bar { position: fixed; left: 12px; right: 12px; bottom: 10px; z-index: 60; margin: 0; }
}
@media (max-width: 600px) {
  .batch-bar { left: 8px; right: 8px; bottom: 8px; gap: 8px 10px; }
  .bb-sep, .bb-ghost:not(.bb-options) { display: none; }
  .bb-choices { flex-basis: 100%; order: 1; }
  .bb-end { flex: 1 1 100%; order: 2; }
  .bb-ghost, .bb-primary { min-height: 44px; }
  .bb-primary { flex: 1; }
  .bb-link { padding: 8px 0; }
}
:root[data-theme='light'] .batch-bar { background: #fff; }
</style>
