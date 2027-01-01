<script setup lang="ts">
// "Following": every piece of a title in one list, with the creator it follows
// and how much of it (season posters and title cards are many).
import SectionCard from '@/components/ui/SectionCard.vue'
import UiButton from '@/components/ui/UiButton.vue'

export interface FollowLine {
  id: string
  label: string
  /** Who, and how many of how many. Empty: `text` says why. */
  who: { name: string; count: string }[]
  text: string
  warn?: boolean
  tip?: string
  action?: 'stop' | 'again'
  /** A tab to open for more. */
  opens?: boolean
}
defineProps<{ lines: FollowLine[]; busy?: boolean; canImport?: boolean }>()
defineEmits<{ (e: 'open', id: string): void; (e: 'action', id: string, action: 'stop' | 'again'): void; (e: 'import'): void }>()
</script>

<template>
  <SectionCard title="Following">
    <template v-if="canImport" #actions><UiButton size="sm" @click="$emit('import')">MediUX sets</UiButton></template>
    <ul class="tf">
      <li v-for="l in lines" :key="l.id">
        <button v-if="l.opens" type="button" class="tf-name tf-open" :title="`Open ${l.label}`" @click="$emit('open', l.id)">{{ l.label }}</button>
        <span v-else class="tf-name">{{ l.label }}</span>
        <span class="tf-who" :title="l.tip">
          <span v-for="w in l.who" :key="w.name" class="tf-on"><i aria-hidden="true"></i>{{ w.name }}<small v-if="w.count">{{ w.count }}</small></span>
          <span v-if="l.text" :class="{ 'tf-warn': l.warn }">{{ l.text }}</span>
        </span>
        <UiButton v-if="l.action" size="sm" variant="ghost" :disabled="busy" :aria-label="`${l.action === 'stop' ? 'Stop following' : 'Follow again'}: ${l.label}`"
          @click="$emit('action', l.id, l.action)">{{ l.action === 'stop' ? 'Stop' : 'Follow again' }}</UiButton>
      </li>
    </ul>
  </SectionCard>
</template>

<style scoped>
.tf { list-style: none; margin: 0; padding: 0; font-size: var(--fs-small); }
.tf li { display: grid; grid-template-columns: 110px minmax(0, 1fr) auto; align-items: center; gap: var(--space-3); min-height: 42px; border-bottom: 1px solid var(--border); }
.tf li:last-child { border-bottom: 0; }
.tf-name { color: var(--text-secondary); }
.tf-open { padding: 0; border: 0; background: none; font: inherit; text-align: left; cursor: pointer; text-decoration: underline; text-decoration-color: var(--border); text-underline-offset: 3px; }
.tf-open:hover { color: var(--text-primary); text-decoration-color: currentColor; }
.tf-who { display: flex; flex-wrap: wrap; gap: 2px var(--space-3); min-width: 0; color: var(--text-secondary); }
.tf-on { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; color: var(--text-primary); }
.tf-on i { flex: none; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); }
.tf-on small { font-size: var(--fs-meta); font-weight: 400; color: var(--text-secondary); }
.tf-warn { color: var(--warning); }
@media (max-width: 560px) { .tf li { min-height: 48px; } .tf-open { min-height: 44px; } }
</style>
