<script setup lang="ts">
defineProps<{ title: string; message?: string }>()
</script>

<template>
  <div class="ui-empty">
    <h2>{{ title }}</h2>
    <p v-if="message">{{ message }}</p>
    <div v-if="$slots.default" class="ui-empty-actions"><slot /></div>
  </div>
</template>

<style scoped>
.ui-empty { display: flex; flex-direction: column; align-items: center; gap: var(--space-2); padding: var(--space-8) var(--space-4); text-align: center; }
h2 { margin: 0; font-size: var(--fs-lead); font-weight: 600; color: var(--text-primary); }
p { margin: 0; max-width: 55ch; font-size: var(--fs-body); color: var(--text-secondary); }
.ui-empty-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--space-2); margin-top: var(--space-2); }
</style>
