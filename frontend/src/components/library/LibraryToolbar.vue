<script setup lang="ts">
// The Titles toolbar: status chips, then sort, select, view and the other
// filters behind one Filters button.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import type { ChipKey } from './useLibraryBrowser'

const props = defineProps<{
  chips: { key: ChipKey; label: string; count: number | null; title: string }[]
  chip: ChipKey
  view: 'grid' | 'list'
  sort: string // "<field>:<order>"
  selecting: boolean
  activeFilters: number
  // A filter worth naming next to the chips, with its own remove button.
  named?: string
}>()
const emit = defineEmits<{
  (e: 'update:chip', v: ChipKey): void
  (e: 'update:view', v: 'grid' | 'list'): void
  (e: 'update:sort', v: string): void
  (e: 'toggle-select'): void
  (e: 'clear-filters'): void
  (e: 'clear-named'): void
}>()

// What the picked filter means (v2.3.0-beta.23).
const note = computed(() => props.chip === 'all' ? '' : props.chips.find(c => c.key === props.chip)?.title || '')

const open = ref(false)
const root = ref<HTMLElement | null>(null)
const button = ref<InstanceType<typeof UiButton> | null>(null)
function onDoc(e: MouseEvent) {
  if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false
}
function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape' || !open.value) return
  open.value = false
  ;(button.value?.$el as HTMLElement | undefined)?.focus()
}
onMounted(() => { document.addEventListener('click', onDoc); document.addEventListener('keydown', onKey) })
onBeforeUnmount(() => { document.removeEventListener('click', onDoc); document.removeEventListener('keydown', onKey) })
</script>

<template>
  <div class="lib-toolbar">
    <div v-if="named || chips.length > 1" class="chips" role="group" aria-label="Show">
      <button v-if="named" type="button" class="chip on" :aria-label="`Remove filter: ${named}`" @click="emit('clear-named')">
        {{ named }}<span aria-hidden="true">×</span>
      </button>
      <button v-for="c in chips" :key="c.key" type="button" class="chip" :class="{ on: chip === c.key }"
              :aria-pressed="chip === c.key" :title="c.title" @click="emit('update:chip', c.key)">
        {{ c.label }}<span v-if="c.count !== null" class="chip-n">{{ c.count.toLocaleString() }}</span>
      </button>
    </div>
    <div class="tools">
      <select class="sort" aria-label="Sort" :value="sort" @change="emit('update:sort', ($event.target as HTMLSelectElement).value)">
        <option value="addedAt:desc">Recently added</option>
        <option value="addedAt:asc">Oldest added</option>
        <option value="title:asc">Title A to Z</option>
        <option value="title:desc">Title Z to A</option>
        <option value="year:desc">Year, newest</option>
        <option value="year:asc">Year, oldest</option>
      </select>
      <div ref="root" class="filters">
        <UiButton ref="button" size="sm" :aria-expanded="open" aria-haspopup="dialog" @click="open = !open">
          Filters<span v-if="activeFilters" class="chip-n" :aria-label="`${activeFilters} active`">{{ activeFilters }}</span>
        </UiButton>
        <div v-if="open" class="panel" role="dialog" aria-label="Filters">
          <slot name="filters" />
          <UiButton v-if="activeFilters" variant="ghost" size="sm" @click="emit('clear-filters')">Clear filters</UiButton>
        </div>
      </div>
      <UiButton v-if="view === 'grid'" size="sm" :variant="selecting ? 'primary' : 'secondary'" :aria-pressed="selecting" @click="emit('toggle-select')">
        {{ selecting ? 'Done' : 'Select' }}
      </UiButton>
      <div class="views" role="group" aria-label="View">
        <button type="button" :class="{ on: view === 'grid' }" :aria-pressed="view === 'grid'" @click="emit('update:view', 'grid')">Posters</button>
        <button type="button" :class="{ on: view === 'list' }" :aria-pressed="view === 'list'" @click="emit('update:view', 'list')">List</button>
      </div>
      <slot name="more" />
    </div>
    <p v-if="note" class="chip-note" role="status">{{ note }}</p>
  </div>
</template>

<style scoped>
.lib-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2) var(--space-4); }
.chips { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.chip {
  display: inline-flex; align-items: center; gap: 6px; min-height: 30px; padding: 0 12px; border-radius: 999px;
  border: 1px solid var(--border); background: transparent; color: var(--text-secondary);
  font-size: var(--fs-small); cursor: pointer;
}
.chip:hover { color: var(--text-primary); }
.chip.on { color: var(--text-primary); border-color: var(--accent); background: color-mix(in srgb, var(--accent) 14%, transparent); }
.chip-n { font-variant-numeric: tabular-nums; font-weight: 600; color: var(--text-primary); }
.chip:focus-visible, .views button:focus-visible, .sort:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.tools { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); margin-left: auto; }
.sort {
  height: 30px; padding: 0 8px; border-radius: var(--radius-sm); border: 1px solid var(--border);
  background: var(--surface-soft); color: var(--text-primary); font-size: var(--fs-small);
}
.views { display: inline-flex; border: 1px solid var(--border); border-radius: var(--radius-sm); overflow: hidden; }
.views button { min-height: 28px; padding: 0 12px; border: 0; background: transparent; color: var(--text-secondary); font-size: var(--fs-small); cursor: pointer; }
.views button.on { background: var(--surface-soft); color: var(--text-primary); font-weight: 600; }
.views button:focus-visible { outline-offset: -2px; }
.filters { position: relative; }
.panel {
  position: absolute; right: 0; top: calc(100% + 4px); z-index: 40; width: 280px; max-width: calc(100vw - 32px);
  display: flex; flex-direction: column; gap: var(--space-3); padding: var(--space-3);
  background: var(--surface-soft); border: 1px solid var(--border); border-radius: var(--radius-md);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
}
.panel :slotted(label) { display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-meta); color: var(--text-secondary); }
.panel :slotted(label.check) { flex-direction: row; align-items: center; gap: var(--space-2); font-size: var(--fs-small); color: var(--text-primary); }
.panel :slotted(select) {
  width: 100%; min-height: 32px; padding: 0 8px; border-radius: var(--radius-sm); border: 1px solid var(--border);
  background: var(--surface); color: var(--text-primary); font-size: var(--fs-small);
}
/* Same height across the row, big enough for a finger. */
@media (pointer: coarse) {
  .chip, .sort, .views button, .tools :deep(.more-btn), .tools :deep(.ui-btn) { height: 40px; min-height: 40px; }
}
@media (max-width: 640px) {
  .sort { flex: 1 1 130px; min-width: 130px; }
  .chips { flex-wrap: nowrap; overflow-x: auto; max-width: 100%; padding: 2px; }
  .chip { flex: none; }
  .tools { margin-left: 0; width: 100%; }
  /* The panel spans the toolbar, not the button, so it stays on screen. */
  .tools { position: relative; }
  .filters { position: static; }
  .panel { left: 0; right: auto; width: 100%; max-width: 100%; }
}
.chip-note { flex-basis: 100%; margin: 0; color: var(--text-secondary); font-size: var(--fs-small); }
</style>
