<script setup lang="ts">
// The page's one Save bar. Shows only with something to save (or to report).
import { ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useBottomBar } from '@/composables/useBottomBar'

defineProps<{ count: number; note: string; status: string; busy?: boolean }>()
const emit = defineEmits<{ (e: 'save'): void; (e: 'discard'): void }>()
const el = ref<HTMLElement | null>(null)
useBottomBar(el)
</script>

<template>
  <div v-if="count || status" ref="el" class="save-bar" role="status">
    <span class="save-text">
      <template v-if="count"><strong>{{ count }} unsaved change{{ count === 1 ? '' : 's' }}.</strong> {{ note }}</template>
      <span v-if="status" class="save-status" :class="{ error: /^(Error|Not saved)|failed|error/i.test(status) }">{{ status }}</span>
    </span>
    <template v-if="count">
      <UiButton size="sm" :disabled="busy" @click="emit('discard')">Discard</UiButton>
      <UiButton size="sm" variant="primary" :busy="busy" @click="emit('save')">Save</UiButton>
    </template>
  </div>
</template>

<style scoped>
.save-bar { position: sticky; bottom: var(--space-4); z-index: 20; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-3); margin-top: var(--space-4); padding: 10px 14px; border-radius: var(--radius-lg); background: var(--surface-soft); border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent); box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3); }
.save-text { flex: 1 1 220px; font-size: var(--fs-small); color: var(--text-primary); }
.save-status { display: inline-block; margin-left: 6px; color: var(--success); }
.save-status.error { color: var(--danger); }
</style>
