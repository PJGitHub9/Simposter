<script setup lang="ts">
// The picked overlay beside the list: what uses it, when it shows, its layers,
// and a preview on one of your titles (the page draws into the slot).
import { computed } from 'vue'
import { elementNoun, elementPlace, elementWhen, type DescribedElement } from '@/services/overlayLabels'
import { describeCondition } from '@/services/overlayFields'
import type { OverlayCondition } from '@/services/overlayEngine'

const props = defineProps<{
  name: string
  elements: DescribedElement[]
  conditions?: OverlayCondition[]
  used: string
  usedTitle: string
  usedKnown: boolean
}>()
const rules = computed(() => (props.conditions || []).map(c => describeCondition(c)))
</script>

<template>
  <section class="od" :aria-label="name">
    <div class="od-head">
      <h2>{{ name }}</h2>
      <slot name="actions" />
    </div>
    <p v-if="used" class="od-muted" :title="usedTitle">Used by: {{ used }}</p>
    <p v-else-if="usedKnown" class="od-muted">Not in a preset yet. Tick it in a preset to use it.</p>
    <div class="od-body">
      <div class="od-preview"><slot name="preview" /></div>
      <div class="od-info">
        <h3>Shows when</h3>
        <ul v-if="rules.length" class="od-rules">
          <li v-for="(r, i) in rules" :key="i">{{ i ? 'and ' : '' }}{{ r }}</li>
        </ul>
        <p v-else class="od-muted">Always. Each layer can have its own rule.</p>
        <h3>Layers</h3>
        <p v-if="!elements.length" class="od-muted">No layers yet.</p>
        <ul v-else class="od-layers">
          <li v-for="(el, i) in elements" :key="i">
            <strong>{{ el.name || elementNoun(el) }}</strong>
            <span>{{ elementPlace(el) }} · {{ elementWhen(el) }}</span>
          </li>
        </ul>
        <slot name="notes" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.od { min-width: 0; display: flex; flex-direction: column; gap: var(--space-3); padding: var(--space-4); background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); }
.od-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); }
h2 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary); overflow-wrap: anywhere; }
h3 { margin: var(--space-2) 0 0; font-size: var(--fs-small); color: var(--text-primary); }
h3:first-child { margin-top: 0; }
.od-muted { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
.od-body { display: flex; flex-wrap: wrap; gap: var(--space-4); align-items: flex-start; }
.od-preview { flex: 0 1 300px; min-width: 0; display: flex; flex-direction: column; gap: var(--space-2); }
.od-info { flex: 1 1 220px; min-width: 0; display: flex; flex-direction: column; gap: var(--space-1); }
ul { list-style: none; margin: 0; padding: 0; }
.od-rules { font-size: var(--fs-small); color: var(--text-secondary); }
.od-layers { max-height: 360px; overflow-y: auto; }
.od-layers li { display: flex; flex-direction: column; padding: 6px 0; border-bottom: 1px solid var(--border); }
.od-layers strong { font-size: var(--fs-small); color: var(--text-primary); font-weight: 500; overflow-wrap: anywhere; }
.od-layers span { font-size: var(--fs-meta); color: var(--text-secondary); overflow-wrap: anywhere; }
</style>
