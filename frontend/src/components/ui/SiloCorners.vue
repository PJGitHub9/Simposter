<script setup lang="ts">
// Shown next to a preview when a Silo server is set up.
import { useSiloCorners } from '@/composables/useSiloCorners'
const { corners, hasSilo } = useSiloCorners()
</script>

<template>
  <label v-if="hasSilo" class="silo-corners" title="Silo rounds the corners of posters. See what it cuts off. Only this preview changes, not the poster that's sent.">
    <span>Corners</span>
    <select v-model="corners">
      <option value="">Square</option>
      <option value="computer">Silo, computer</option>
      <option value="phone">Silo, phone</option>
    </select>
  </label>
</template>

<style scoped>
.silo-corners { display: inline-flex; align-items: center; gap: 8px; margin: 0; font-size: var(--fs-small); font-weight: 400; color: var(--text-secondary); }
select { width: auto; min-width: 0; padding: 4px 8px; font-size: var(--fs-small); color: var(--text-primary); background: var(--surface-2, var(--surface)); border: 1px solid var(--border); border-radius: var(--radius-sm, 6px); }
</style>
