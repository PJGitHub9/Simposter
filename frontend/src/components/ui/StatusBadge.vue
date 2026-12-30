<script setup lang="ts">
withDefaults(defineProps<{
  tone?: 'neutral' | 'accent' | 'success' | 'warning' | 'danger' | 'info'
  dot?: boolean
}>(), { tone: 'neutral' })
</script>

<template>
  <span :class="['ui-badge', `ui-badge-${tone}`]"><span v-if="dot" class="ui-badge-dot" aria-hidden="true"></span><slot /></span>
</template>

<style scoped>
.ui-badge { --tone: var(--text-secondary); display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px; border-radius: 999px; font-size: var(--fs-meta); font-weight: 500; line-height: 1.5; white-space: nowrap; color: var(--tone); background: color-mix(in srgb, var(--tone) 13%, transparent); }
.ui-badge-accent { --tone: var(--accent); }
.ui-badge-success { --tone: var(--success); }
.ui-badge-warning { --tone: var(--warning); }
.ui-badge-danger { --tone: var(--danger); }
.ui-badge-info { --tone: var(--info); }
.ui-badge-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
</style>
