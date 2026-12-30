<script setup lang="ts">
// One card of settings rows. Says how many advanced rows it is hiding.
import { computed, provide, reactive } from 'vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import { CARD_KEY, showAdvanced } from './rows'

const props = defineProps<{
  title?: string; description?: string; unsaved?: boolean
  // off: not on this page now. wide: both columns.
  off?: boolean; wide?: boolean
}>()

const hidden = reactive<Record<string, boolean>>({})
const rows = reactive<Record<string, true>>({})
provide(CARD_KEY, {
  set: (id, h) => { rows[id] = true; if (h) hidden[id] = true; else delete hidden[id] },
  drop: id => { delete rows[id]; delete hidden[id] },
})
const count = computed(() => Object.keys(hidden).length)
// Nothing but advanced rows: one line instead of an empty card.
const folded = computed(() => !!props.title && count.value > 0 && count.value === Object.keys(rows).length)
</script>

<template>
  <p v-if="folded && !off" class="sc-fold">
    {{ title }}: advanced <button type="button" class="link-btn" :aria-label="`Show ${title}`" @click="showAdvanced = true">Show</button>
  </p>
  <SectionCard v-show="!folded && !off" class="sc" :class="{ 'sc-unsaved': unsaved, 'sc-wide': wide }" :data-card="props.title" :title="title" :description="description">
    <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    <slot />
    <p v-if="count && !folded" class="sc-hidden">
      {{ count }} advanced setting{{ count === 1 ? '' : 's' }} hidden
      <button type="button" class="link-btn" @click="showAdvanced = true">Show</button>
    </p>
  </SectionCard>
</template>

<style scoped>
.sc { margin-bottom: var(--space-4); }
.sc-unsaved { border-color: color-mix(in srgb, var(--warning) 55%, transparent); }
.sc-fold { margin: 0 0 var(--space-3); padding: 0 var(--space-4); font-size: var(--fs-small); color: var(--text-tertiary); }
.sc-hidden { margin: var(--space-3) 0 0; font-size: var(--fs-small); color: var(--text-tertiary); }
</style>
