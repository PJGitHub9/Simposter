<script setup lang="ts">
withDefaults(defineProps<{
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md'
  type?: 'button' | 'submit'
  busy?: boolean
  disabled?: boolean
}>(), { variant: 'secondary', size: 'md', type: 'button' })
</script>

<template>
  <button :type="type" :class="['ui-btn', `ui-btn-${variant}`, `ui-btn-${size}`]" :disabled="disabled || busy" :aria-busy="busy || undefined">
    <span v-if="busy" class="ui-btn-spinner" aria-hidden="true"></span>
    <slot />
  </button>
</template>

<style scoped>
.ui-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-height: 36px;
  padding: 0 14px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  font-size: var(--fs-body);
  font-weight: 500;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.15s, border-color 0.15s, color 0.15s;
}
.ui-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.ui-btn-sm { min-height: 28px; padding: 0 10px; font-size: var(--fs-small); }
.ui-btn-primary { background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.ui-btn-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 88%, white); }
.ui-btn-secondary { background: var(--surface-soft); color: var(--text-primary); border-color: color-mix(in srgb, var(--text-primary) 16%, transparent); }
.ui-btn-secondary:hover:not(:disabled) { border-color: color-mix(in srgb, var(--text-primary) 32%, transparent); }
.ui-btn-ghost { background: transparent; color: var(--text-secondary); }
.ui-btn-ghost:hover:not(:disabled) { background: color-mix(in srgb, var(--text-primary) 7%, transparent); color: var(--text-primary); }
.ui-btn-danger { background: color-mix(in srgb, var(--danger) 14%, transparent); color: var(--danger); border-color: color-mix(in srgb, var(--danger) 45%, transparent); }
.ui-btn-danger:hover:not(:disabled) { background: color-mix(in srgb, var(--danger) 24%, transparent); }
.ui-btn-spinner { width: 14px; height: 14px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: ui-spin 0.7s linear infinite; }
@keyframes ui-spin { to { transform: rotate(360deg); } }
@media (pointer: coarse) { .ui-btn { min-height: 44px; } }
@media (prefers-reduced-motion: reduce) { .ui-btn-spinner { animation-duration: 3s; } }
</style>
