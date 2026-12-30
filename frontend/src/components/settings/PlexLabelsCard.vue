<script setup lang="ts">
// The Plex labels one library takes off when a poster is sent.
import { computed } from 'vue'
import SettingsCard from './SettingsCard.vue'
import { KOMETA_LABEL } from '@/services/labelsToRemove'

export interface LabelLibrary { id: string; name: string; tv: boolean; labels: string[]; remove: string[] }
const props = defineProps<{ library: LabelLibrary; title: string; kometa: boolean; loading: boolean; unsaved?: boolean }>()
defineEmits<{ toggle: [label: string]; refresh: [] }>()

const locked = (label: string) => props.kometa && label === KOMETA_LABEL
const on = (label: string) => locked(label) || props.library.remove.includes(label)
const choices = computed(() => [...new Set([...props.library.labels, ...props.library.remove, ...(props.kometa ? [KOMETA_LABEL] : [])])]
  .sort((a, b) => a.localeCompare(b)))
</script>

<template>
  <SettingsCard :title="title" description="Tick the labels Plex should lose when Simposter sends a poster. Kometa's Overlay label, for example." :unsaved="unsaved">
    <div data-setting="Plex labels to remove" data-help="Taken off when a poster is sent, for each Plex library">
      <div v-if="choices.length" class="labels">
        <label v-for="l in choices" :key="l" :class="{ on: on(l) }" :title="locked(l) ? 'Always removed while Kometa compatibility is on (Settings → Files and Kometa)' : undefined">
          <input type="checkbox" :checked="on(l)" :disabled="locked(l)" @change="$emit('toggle', l)" /> <span>{{ l }}</span>
        </label>
      </div>
      <p v-else class="help-text">No labels found in this Plex library yet. Scan it, then refresh.</p>
      <button type="button" class="link-btn" :disabled="loading" @click="$emit('refresh')">{{ loading ? 'Loading...' : 'Refresh labels' }}</button>
    </div>
  </SettingsCard>
</template>

<style scoped>
.labels { display: flex; flex-wrap: wrap; gap: var(--space-2); margin-bottom: var(--space-3); max-height: 260px; overflow: auto; }
.labels label { display: flex; align-items: center; gap: var(--space-2); min-height: 32px; padding: 0 12px; border: 1px solid var(--border); border-radius: 999px; font-size: var(--fs-small); cursor: pointer; }
.labels label.on { border-color: var(--accent); }
</style>
