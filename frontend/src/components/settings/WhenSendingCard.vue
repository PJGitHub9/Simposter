<script setup lang="ts">
// What goes along with every poster sent: the logo, and Plex labels to add and
// to remove (each Plex library has its own list to remove).
import SettingsCard from './SettingsCard.vue'
import SettingsRow from './SettingsRow.vue'
import { KOMETA_LABEL } from '@/services/labelsToRemove'

export interface LabelLibrary { id: string; name: string; tv: boolean; labels: string[]; remove: string[] }

const props = defineProps<{
  off?: boolean; unsaved?: boolean; plex: boolean
  sendLogos: boolean; labelToAdd: string
  libraries: LabelLibrary[]; kometa: boolean; loading: boolean
}>()
const emit = defineEmits<{
  'update:sendLogos': [value: boolean]
  'update:labelToAdd': [value: string]
  toggle: [library: LabelLibrary, label: string]
  refresh: []
}>()

const locked = (label: string) => props.kometa && label === KOMETA_LABEL
const on = (lib: LabelLibrary, label: string) => locked(label) || lib.remove.includes(label)
const choices = (lib: LabelLibrary) => [...new Set([...lib.labels, ...lib.remove, ...(props.kometa ? [KOMETA_LABEL] : [])])].sort((a, b) => a.localeCompare(b))
const removed = (lib: LabelLibrary) => choices(lib).filter(l => on(lib, l)).join(', ')
</script>

<template>
  <SettingsCard :off="off" title="When a poster is sent" :unsaved="unsaved">
    <SettingsRow label="Send the logo with each poster" help="From the editor and Batch Edit (which has its own box starting from this).">
      <template #default="{ id }">
        <input :id="id" type="checkbox" role="switch" :checked="sendLogos" @change="emit('update:sendLogos', ($event.target as HTMLInputElement).checked)" />
      </template>
    </SettingsRow>
    <template v-if="plex">
      <SettingsRow label="Plex label to add" help="On every title Simposter sends a poster for. Blank: off.">
        <template #default="{ id }"><input :id="id" type="text" :value="labelToAdd" placeholder="e.g. Simposter" @input="emit('update:labelToAdd', ($event.target as HTMLInputElement).value)" /></template>
      </SettingsRow>
      <SettingsRow v-if="libraries.length" label="Plex labels to remove" group wide help="Taken off when a poster is sent, for each Plex library.">
        <details v-for="lib in libraries" :key="lib.id" class="fold">
          <summary><span class="fold-name">{{ lib.name }}</span><span class="fold-what">{{ removed(lib) || 'None' }}</span></summary>
          <div class="fold-body">
            <div v-if="choices(lib).length" class="labels">
              <label v-for="l in choices(lib)" :key="l" :title="locked(l) ? 'Always removed while Kometa compatibility is on (Settings → Files and Kometa)' : undefined">
                <input type="checkbox" :checked="on(lib, l)" :disabled="locked(l)" @change="emit('toggle', lib, l)" /> <span>{{ l }}</span>
              </label>
            </div>
            <p v-else class="help-text">No labels found in this Plex library yet. Scan it, then refresh.</p>
            <button type="button" class="link-btn" :disabled="loading" @click="emit('refresh')">{{ loading ? 'Loading...' : 'Refresh labels' }}</button>
          </div>
        </details>
      </SettingsRow>
    </template>
  </SettingsCard>
</template>

<style scoped>
.labels { display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4); margin: var(--space-2) 0; max-height: 240px; overflow: auto; }
.labels label { display: flex; align-items: center; gap: var(--space-2); font-size: var(--fs-small); }
</style>
