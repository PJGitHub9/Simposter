<script setup lang="ts">
defineProps<{ title?: string; description?: string }>()
</script>

<template>
  <section class="ui-card">
    <header v-if="title || $slots.actions" class="ui-card-head">
      <div>
        <h2 v-if="title">{{ title }}</h2>
        <p v-if="description">{{ description }}</p>
      </div>
      <div v-if="$slots.actions" class="ui-card-actions"><slot name="actions" /></div>
    </header>
    <slot />
  </section>
</template>

<style scoped>
.ui-card { padding: var(--space-5); background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); }
.ui-card-head { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: var(--space-3); margin-bottom: var(--space-4); }
h2 { margin: 0; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
p { margin: var(--space-1) 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.ui-card-actions { display: flex; flex-wrap: wrap; gap: var(--space-2); }
@media (max-width: 640px) { .ui-card { padding: var(--space-4); } }
</style>
