<script setup lang="ts">
defineProps<{ label: string; help?: string; forId?: string }>()
</script>

<template>
  <div class="ui-setting">
    <div class="ui-setting-text">
      <component :is="forId ? 'label' : 'span'" :for="forId" class="ui-setting-label">{{ label }}<slot name="tag" /></component>
      <p v-if="help || $slots.help"><slot name="help">{{ help }}</slot></p>
    </div>
    <div class="ui-setting-control"><slot /></div>
  </div>
</template>

<style scoped>
.ui-setting { display: flex; align-items: center; justify-content: space-between; gap: var(--space-6); padding: var(--space-3) 0; }
.ui-setting + .ui-setting { border-top: 1px solid var(--border); }
.ui-setting-text { min-width: 0; }
.ui-setting-label { display: inline-flex; align-items: center; gap: var(--space-2); font-size: var(--fs-body); font-weight: 500; color: var(--text-primary); }
p { margin: 2px 0 0; max-width: 65ch; font-size: var(--fs-small); color: var(--text-secondary); }
.ui-setting-control { flex-shrink: 0; }
@media (max-width: 640px) { .ui-setting { flex-direction: column; align-items: stretch; gap: var(--space-2); } }
</style>
