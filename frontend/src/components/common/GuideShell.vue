<script setup lang="ts">
// pr-116 edits: the frame of every step-by-step walkthrough (the Poster setup
// guide, the library Artwork guide and the Batch Edit import guide). It uses
// the app's own pieces so the guides look like the rest of Simposter: the
// modal-overlay (fades in with UI animations on), the theme surface and
// border, .btn-plex for the main action and .btn-save for the others.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps<{ title: string; index: number; count: number; finishLabel?: string; canNext?: boolean; busy?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'back'): void; (e: 'next'): void; (e: 'finish'): void }>()

const box = ref<HTMLElement | null>(null)
const pct = computed(() => props.count > 0 ? Math.round(((props.index + 1) / props.count) * 100) : 0)
const last = computed(() => props.index >= props.count - 1)

// Capture phase, and stop it there: a guide opened from a library's settings
// window must close only itself, not the window behind it.
function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  e.stopImmediatePropagation()
  if (!props.busy) emit('close')
}
onMounted(() => { window.addEventListener('keydown', onKey, true); box.value?.focus() })
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <Teleport to="body">
    <div class="modal-overlay gs-overlay" @click.self="!busy && emit('close')">
      <div ref="box" class="gs" role="dialog" aria-modal="true" :aria-label="title" tabindex="-1">
        <div class="gs-head">
          <div class="gs-titles">
            <h2 class="gs-title">{{ title }}</h2>
            <span v-if="count > 1" class="gs-count">Step {{ index + 1 }} of {{ count }}</span>
          </div>
          <button type="button" class="gs-x" aria-label="Close" :disabled="busy" @click="emit('close')">
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" /></svg>
          </button>
        </div>
        <div v-if="count > 1" class="gs-progress" role="progressbar" :aria-valuenow="index + 1" aria-valuemin="1" :aria-valuemax="count">
          <span class="gs-progress-fill" :style="{ width: `${pct}%` }" />
        </div>
        <div class="gs-body">
          <div :key="index" class="gs-step"><slot /></div>
        </div>
        <div class="gs-foot">
          <button v-if="index > 0" type="button" class="btn-save gs-btn" :disabled="busy" @click="emit('back')">Back</button>
          <span class="gs-spacer" />
          <button type="button" class="btn-save gs-btn" :disabled="busy" @click="emit('close')">Cancel</button>
          <button v-if="!last" type="button" class="btn-plex gs-btn" :disabled="canNext === false || busy" @click="emit('next')">Next</button>
          <button v-else type="button" class="btn-plex gs-btn" :disabled="busy || canNext === false" @click="emit('finish')">{{ finishLabel || 'Done' }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.gs-overlay { position: fixed; inset: 0; z-index: 1300; display: flex; align-items: center; justify-content: center; padding: 20px; background: rgba(0, 0, 0, 0.6); }
.gs {
  width: min(640px, 100%); max-height: min(88vh, 820px); display: flex; flex-direction: column;
  background: var(--surface); color: var(--text-primary);
  border: 1px solid color-mix(in srgb, var(--text-primary) 10%, transparent);
  border-radius: 14px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5); outline: none; overflow: hidden;
}
.gs-head { display: flex; align-items: flex-start; gap: 12px; padding: 20px 24px 14px; }
.gs-titles { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.gs-title { margin: 0; font-size: var(--fs-title); font-weight: 600; line-height: 1.25; color: var(--text-primary); }
.gs-count { font-size: var(--fs-meta); color: var(--text-tertiary); }
.gs-x {
  margin-left: auto; flex: none; width: 30px; height: 30px; display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid transparent; border-radius: 8px; background: transparent; color: var(--text-secondary); cursor: pointer;
}
.gs-x:hover:not(:disabled) { color: var(--text-primary); background: color-mix(in srgb, var(--text-primary) 7%, transparent); }
.gs-progress { height: 3px; margin: 0 24px; border-radius: 3px; background: color-mix(in srgb, var(--text-primary) 8%, transparent); overflow: hidden; }
.gs-progress-fill { display: block; height: 100%; border-radius: inherit; background: var(--accent); }
.gs-body { padding: 18px 24px 20px; overflow: auto; }
.gs-step { display: flex; flex-direction: column; gap: 12px; font-size: var(--fs-small); }
.gs-foot { display: flex; align-items: center; gap: 10px; padding: 14px 24px; border-top: 1px solid var(--border); background: color-mix(in srgb, var(--text-primary) 2%, transparent); }
.gs-spacer { flex: 1; }
.gs-btn { font-size: var(--fs-small); padding: 8px 16px; }
.gs-btn:disabled { opacity: 0.45; cursor: not-allowed; }

/* The content of each step (shared by every guide). */
.gs-step :deep(h3) { margin: 0; font-size: var(--fs-lead); font-weight: 600; line-height: 1.3; color: var(--text-primary); }
.gs-step :deep(p) { margin: 0; color: var(--text-secondary); line-height: 1.5; }
.gs-step :deep(strong) { color: var(--text-primary); font-weight: 600; }
.gs-step :deep(.g-note) { font-size: var(--fs-meta); color: var(--text-tertiary); line-height: 1.5; }
.gs-step :deep(.g-warn) {
  padding: 8px 12px; border-radius: 8px; font-size: var(--fs-meta); line-height: 1.5; color: #fbbf24;
  border: 1px solid color-mix(in srgb, #fbbf24 30%, transparent); background: color-mix(in srgb, #fbbf24 8%, transparent);
}
.gs-step :deep(.g-err) { font-size: var(--fs-meta); color: #ff6b6b; }
.gs-step :deep(.g-ok) { font-size: var(--fs-meta); color: var(--accent); }
.gs-step :deep(.g-label) { font-size: var(--fs-meta); color: var(--text-secondary); }
.gs-step :deep(.g-sub) { display: block; font-size: var(--fs-meta); color: var(--text-tertiary); font-weight: 400; line-height: 1.45; }
.gs-step :deep(.g-link) { background: none; border: 0; padding: 0; color: var(--accent); cursor: pointer; font: inherit; }
.gs-step :deep(.g-link:hover) { text-decoration: underline; }

/* A group of choices: a quiet card, like the app's settings boxes. */
.gs-step :deep(.g-block) {
  display: flex; flex-direction: column; gap: 8px; padding: 12px 14px; border-radius: 10px;
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent);
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
}

/* One choice: a selectable row, like the Send to Media Server list. */
.gs-step :deep(.g-opt) {
  display: flex; align-items: flex-start; gap: 10px; padding: 10px 12px; border-radius: 8px; cursor: pointer; line-height: 1.4;
  font-size: var(--fs-body); color: var(--text-primary);
  border: 1px solid color-mix(in srgb, var(--text-primary) 8%, transparent);
  background: color-mix(in srgb, var(--text-primary) 3%, transparent);
  transition: background-color 0.15s, border-color 0.15s;
}
.gs-step :deep(.g-opt:hover:not(.off)) { background: color-mix(in srgb, var(--text-primary) 6%, transparent); border-color: color-mix(in srgb, var(--accent) 30%, transparent); }
.gs-step :deep(.g-opt:has(> input:checked)) { border-color: color-mix(in srgb, var(--accent) 55%, transparent); background: color-mix(in srgb, var(--accent) 8%, transparent); }
.gs-step :deep(.g-opt > span) { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.gs-step :deep(.g-opt.off) { opacity: 0.5; cursor: not-allowed; }
/* Inside a card, choices sit flat. */
.gs-step :deep(.g-block .g-opt) { padding: 4px 0; border: 0; background: none; font-size: var(--fs-small); }
.gs-step :deep(.g-block .g-opt:hover:not(.off)) { background: none; }
.gs-step :deep(.g-check) { display: inline-flex; align-items: center; gap: 8px; cursor: pointer; color: var(--text-primary); }
.gs-step :deep(input[type='radio']), .gs-step :deep(input[type='checkbox']) { width: 15px; height: 15px; flex: none; margin: 2px 0 0; accent-color: var(--accent); cursor: inherit; }
.gs-step :deep(.g-check input) { margin: 0; }

/* A setting under a choice (label and dropdown), indented to the choice's text. */
.gs-step :deep(.g-row) { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-left: 26px; }
.gs-step :deep(.g-row > span:first-child) { min-width: 120px; font-size: var(--fs-meta); color: var(--text-secondary); }
.gs-step :deep(.g-opt.g-row) { margin-left: 26px; }
.gs-step :deep(.g-line) { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.gs-step :deep(select), .gs-step :deep(.g-input) {
  padding: 7px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface-soft); color: var(--text-primary);
  font-size: var(--fs-small); max-width: 100%; min-width: 180px;
}
.gs-step :deep(.g-summary) {
  margin: 0; padding: 12px 14px 12px 32px; display: flex; flex-direction: column; gap: 8px; line-height: 1.5; color: var(--text-primary);
  border-radius: 10px; border: 1px solid color-mix(in srgb, var(--accent) 25%, transparent); background: color-mix(in srgb, var(--accent) 5%, transparent);
}
.gs-step :deep(.g-summary li::marker) { color: var(--accent); }
</style>

<style>
/* Light theme (same pattern as the app's other light overrides). */
:root[data-theme='light'] .gs-step .g-warn { color: #b45309; }
:root[data-theme='light'] .gs-step .g-link,
:root[data-theme='light'] .gs-step .g-ok { color: color-mix(in srgb, var(--accent) 75%, black); }
</style>
