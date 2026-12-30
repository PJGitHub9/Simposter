<script setup lang="ts">
// A small "More" menu for actions that shouldn't sit in the main toolbar
// (heavy or rarely used ones). Put buttons with class "more-item" in the slot.
import { onBeforeUnmount, onMounted, ref } from 'vue'

withDefaults(defineProps<{ label?: string; /** One of its entries is the open page. */ active?: boolean }>(), { label: 'More' })
const open = ref(false)
const root = ref<HTMLElement | null>(null)

function onDoc(e: MouseEvent) {
  if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') open.value = false
}
onMounted(() => { document.addEventListener('click', onDoc); document.addEventListener('keydown', onKey) })
onBeforeUnmount(() => { document.removeEventListener('click', onDoc); document.removeEventListener('keydown', onKey) })
</script>

<template>
  <div ref="root" class="more">
    <button type="button" class="more-btn" :class="{ active }" :aria-expanded="open" aria-haspopup="menu" @click="open = !open">
      {{ label }}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><polyline points="6 9 12 15 18 9" /></svg>
    </button>
    <div v-if="open" class="more-menu" role="menu" @click="open = false">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.more { position: relative; }
.more-btn {
  display: inline-flex; align-items: center; gap: 6px;
  height: 30px; padding: 0 12px; border-radius: 6px;
  border: 1px solid var(--border); background: transparent;
  color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.more-btn.active { color: var(--text-primary); font-weight: 600; border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, transparent); }
.more-btn:hover { color: var(--text-primary); }
.more-menu {
  position: absolute; right: 0; top: calc(100% + 4px); z-index: 50;
  min-width: 220px; padding: 4px; border-radius: 8px;
  background: var(--surface-soft); border: 1px solid var(--border);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
  display: flex; flex-direction: column;
}
.more-menu :slotted(.more-item) {
  display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
  padding: 8px 10px; border: 0; border-radius: 6px; background: transparent;
  color: var(--text-primary); font: inherit; font-size: var(--fs-small); text-align: left; cursor: pointer;
}
.more-menu :slotted(.more-item:hover:not(:disabled)) { background: rgba(255, 255, 255, 0.06); }
.more-menu :slotted(.more-item:disabled) { opacity: 0.5; cursor: not-allowed; }
.more-menu :slotted(.more-item small) { color: var(--text-secondary); font-size: var(--fs-meta); }
.more-menu :slotted(.more-item.danger) { color: #ff8a8a; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .more-menu :slotted(.more-item.danger) { color: color-mix(in srgb, #ff8a8a 55%, black); }
</style>
