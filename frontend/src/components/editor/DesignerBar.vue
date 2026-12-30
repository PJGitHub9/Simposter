<script setup lang="ts">
// The bar over the poster designer, the same for movies and shows: back, the
// title, and the actions. On phones the actions sit at the bottom of the screen.
import { titleYear } from '@/utils/titleYear'
import { ref } from 'vue'
import MoreMenu from '@/components/common/MoreMenu.vue'
import { useFillHeight } from '@/composables/useFillHeight'
import { useBottomBar } from '@/composables/useBottomBar'

defineProps<{ title: string; year?: string | number | null; badge?: string }>()
defineEmits<{ (e: 'back'): void }>()

const bar = ref<HTMLElement | null>(null)
useBottomBar(bar)
const head = ref<HTMLElement | null>(null)
useFillHeight(head)
</script>

<template>
  <header ref="head" class="db">
    <div class="db-head">
      <button type="button" class="db-back" @click="$emit('back')">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>
        Back
      </button>
      <div class="db-title">
        <h1>{{ titleYear(title, year) }}</h1>
        <span v-if="badge" class="db-badge">{{ badge }}</span>
        <slot name="links" />
      </div>
    </div>
    <div ref="bar" class="db-actions">
      <MoreMenu v-if="$slots.more"><slot name="more" /></MoreMenu>
      <slot name="actions" />
    </div>
  </header>
</template>

<style scoped>
.db {
  grid-column: 1 / -1; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2) var(--space-4);
  padding: var(--space-3) var(--space-4); border-bottom: 1px solid var(--border); background: var(--surface);
}
.db-head { display: flex; flex-wrap: wrap; align-items: center; gap: 2px var(--space-4); min-width: 0; flex: 1 1 300px; }
.db-back {
  display: inline-flex; align-items: center; gap: 4px; width: fit-content; padding: 2px 0; border: 0; background: none;
  color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer;
}
.db-back:hover { color: var(--text-primary); }
.db-back:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.db-title { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1) var(--space-3); }
h1 { margin: 0; font-size: var(--fs-heading); font-weight: 600; line-height: 1.25; color: var(--text-primary); overflow-wrap: anywhere; }
.db-badge { padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); font-size: var(--fs-meta); color: var(--text-secondary); }
.db-actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.db-actions :deep(.more-btn) { height: 36px; }
@media (max-width: 900px) {
  .db { order: -3; }
  .db-actions {
    position: fixed; left: 0; right: 0; bottom: 0; z-index: 60; flex-wrap: nowrap;
    padding: var(--space-2) var(--space-3) calc(var(--space-2) + env(safe-area-inset-bottom, 0px));
    background: var(--surface); border-top: 1px solid var(--border); box-shadow: 0 -8px 18px rgba(0, 0, 0, 0.3);
  }
  .db-actions > :deep(.ui-btn) { flex: 1 1 auto; }
  .db-actions :deep(.more-btn) { height: 44px; }
  .db-actions :deep(.more-menu) { left: 0; right: auto; top: auto; bottom: calc(100% + 4px); }
}
</style>
