<script setup lang="ts">
// pr-116 edits: the frame of a step-by-step walkthrough (the library and
// Batch Edit guides), shaped like the poster setup guide.
defineProps<{ title: string; index: number; count: number; finishLabel?: string; canNext?: boolean; busy?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'back'): void; (e: 'next'): void; (e: 'finish'): void }>()
</script>

<template>
  <Teleport to="body">
    <div class="gs-overlay" @click.self="emit('close')" @keydown.esc="emit('close')">
      <div class="gs" role="dialog" :aria-label="title">
        <div class="gs-head">
          <span class="gs-title">{{ title }}</span>
          <span class="gs-count">{{ index + 1 }} of {{ count }}</span>
          <button type="button" class="gs-x" aria-label="Close" @click="emit('close')">×</button>
        </div>
        <div class="gs-body"><slot /></div>
        <div class="gs-foot">
          <button v-if="index > 0" type="button" class="gs-btn" :disabled="busy" @click="emit('back')">Back</button>
          <span class="gs-spacer" />
          <button type="button" class="gs-btn" :disabled="busy" @click="emit('close')">Cancel</button>
          <button v-if="index < count - 1" type="button" class="gs-btn gs-primary" :disabled="canNext === false" @click="emit('next')">Next</button>
          <button v-else type="button" class="gs-btn gs-primary" :disabled="busy" @click="emit('finish')">{{ finishLabel || 'Done' }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.gs-overlay { position: fixed; inset: 0; z-index: 1000; display: flex; align-items: center; justify-content: center; background: rgba(0, 0, 0, 0.6); }
.gs { width: min(620px, 94vw); max-height: 88vh; display: flex; flex-direction: column; border-radius: 12px; border: 1px solid var(--border); background: var(--surface, #12161f); color: var(--text-primary); }
.gs-head { display: flex; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid var(--border); }
.gs-title { font-weight: 600; }
.gs-count { font-size: var(--fs-caption); color: var(--text-tertiary); }
.gs-x { margin-left: auto; background: none; border: none; color: var(--text-secondary); font-size: 20px; cursor: pointer; }
.gs-body { padding: 16px 18px; overflow: auto; display: flex; flex-direction: column; gap: 10px; font-size: var(--fs-small); }
.gs-body :deep(h3) { margin: 0; font-size: 1.05rem; }
.gs-body :deep(p) { margin: 0; color: var(--text-secondary); line-height: 1.4; }
.gs-body :deep(.g-note) { font-size: var(--fs-caption); color: var(--text-tertiary); }
.gs-body :deep(.g-warn) { font-size: var(--fs-caption); color: var(--warning, #e0a83b); }
.gs-body :deep(.g-block) { display: flex; flex-direction: column; gap: 6px; padding: 10px; border: 1px solid var(--border); border-radius: 8px; }
.gs-body :deep(.g-opt) { display: flex; align-items: flex-start; gap: 8px; cursor: pointer; line-height: 1.4; }
.gs-body :deep(.g-opt > span) { display: flex; flex-direction: column; gap: 2px; }
.gs-body :deep(.g-sub) { font-size: var(--fs-caption); color: var(--text-tertiary); }
.gs-body :deep(.g-opt.off) { opacity: 0.55; cursor: default; }
.gs-body :deep(input[type='radio']), .gs-body :deep(input[type='checkbox']) { width: auto; flex: none; margin: 3px 0 0; accent-color: var(--accent); }
.gs-body :deep(.g-row) { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-left: 24px; }
.gs-body :deep(.g-row > span:first-child) { min-width: 120px; color: var(--text-secondary); }
.gs-body :deep(select), .gs-body :deep(.g-input) { padding: 6px 10px; border-radius: 6px; border: 1px solid var(--border); background: var(--input-bg, rgba(255, 255, 255, 0.04)); color: inherit; font-size: var(--fs-small); max-width: 100%; }
.gs-body :deep(.g-summary) { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; line-height: 1.4; }
.gs-foot { display: flex; align-items: center; gap: 8px; padding: 12px 18px; border-top: 1px solid var(--border); }
.gs-spacer { flex: 1; }
.gs-btn { padding: 7px 14px; border-radius: 8px; border: 1px solid var(--border); background: transparent; color: var(--text-primary); cursor: pointer; font-size: var(--fs-small); }
.gs-btn:disabled { opacity: 0.5; cursor: default; }
.gs-primary { background: var(--accent); border-color: var(--accent); color: #0b1220; font-weight: 600; }
</style>
