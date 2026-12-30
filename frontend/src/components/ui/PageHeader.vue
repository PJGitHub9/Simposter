<script setup lang="ts">
// flush: the page already spaces its sections with a flex gap.
defineProps<{ title: string; subtitle?: string; flush?: boolean }>()
</script>

<template>
  <header :class="['ui-page-header', { flush }]">
    <div class="ui-page-heading">
      <h1><slot name="title">{{ title }}</slot></h1>
      <p v-if="subtitle || $slots.subtitle"><slot name="subtitle">{{ subtitle }}</slot></p>
    </div>
    <div v-if="$slots.actions" class="ui-page-actions"><slot name="actions" /></div>
  </header>
</template>

<style scoped>
.ui-page-header { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: var(--space-3) var(--space-4); margin: 0 0 var(--space-4); }
.ui-page-header.flush { margin-bottom: 0; }
.ui-page-heading { min-width: 0; }
h1 { margin: 0; font-size: var(--fs-page); font-weight: 600; line-height: 1.25; letter-spacing: -0.01em; color: var(--text-primary); }
p { margin: var(--space-1) 0 0; max-width: 75ch; font-size: var(--fs-body); color: var(--text-secondary); }
.ui-page-actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
@media (max-width: 640px) { h1 { font-size: var(--fs-heading); } .ui-page-actions { width: 100%; } }
</style>
