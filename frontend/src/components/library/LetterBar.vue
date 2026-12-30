<script setup lang="ts">
// Jump to a letter: only while the list is sorted by title and has pages.
import { computed } from 'vue'
import { sortableTitle } from '@/services/sortTitle'

const props = defineProps<{ items: { title: string }[] }>()
const emit = defineEmits<{ (e: 'jump', index: number): void }>()

const letterOf = (t: string) => {
  const c = sortableTitle(t).normalize('NFD').charAt(0).toUpperCase()
  return c >= 'A' && c <= 'Z' ? c : '#'
}
const first = computed(() => {
  const m = new Map<string, number>()
  props.items.forEach((it, i) => { const l = letterOf(it.title); if (!m.has(l)) m.set(l, i) })
  return m
})
const LETTERS = ['#', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ']
</script>

<template>
  <nav class="letters" aria-label="Jump to a letter">
    <button v-for="l in LETTERS" :key="l" type="button" :disabled="!first.has(l)" :aria-label="l === '#' ? 'Numbers and symbols' : l" @click="emit('jump', first.get(l)!)">{{ l }}</button>
  </nav>
</template>

<style scoped>
.letters { display: flex; justify-content: space-between; gap: 2px; overflow-x: auto; }
button { flex: 1 0 24px; height: 26px; padding: 0; border: 0; border-radius: var(--radius-sm); background: none; color: var(--text-secondary); font: inherit; font-size: var(--fs-small); cursor: pointer; }
button:hover:not(:disabled) { background: color-mix(in srgb, var(--text-primary) 7%, transparent); color: var(--text-primary); }
button:disabled { opacity: 0.3; cursor: default; }
button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
@media (pointer: coarse) { button { flex-basis: 36px; height: 36px; } }
</style>
