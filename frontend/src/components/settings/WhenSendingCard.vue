<script setup lang="ts">
// What every group shares: what goes along with a poster sent (the logo, a Plex
// label), and scanning. The labels to remove are on each group's own page.
import SettingsCard from './SettingsCard.vue'
import SettingsRow from './SettingsRow.vue'

defineProps<{
  off?: boolean; unsaved?: boolean; plex: boolean
  sendLogos: boolean; labelToAdd: string
}>()
const emit = defineEmits<{
  'update:sendLogos': [value: boolean]
  'update:labelToAdd': [value: string]
}>()
</script>

<template>
  <SettingsCard :off="off" title="Every group" :unsaved="unsaved">
    <SettingsRow label="Send the logo with each poster" help="From the editor and Batch Edit (which has its own box starting from this).">
      <template #default="{ id }">
        <input :id="id" type="checkbox" role="switch" :checked="sendLogos" @change="emit('update:sendLogos', ($event.target as HTMLInputElement).checked)" />
      </template>
    </SettingsRow>
    <template v-if="plex">
      <SettingsRow label="Plex label to add" help="On every title Simposter sends a poster for. Blank: off.">
        <template #default="{ id }"><input :id="id" type="text" :value="labelToAdd" placeholder="e.g. Simposter" @input="emit('update:labelToAdd', ($event.target as HTMLInputElement).value)" /></template>
      </SettingsRow>
    </template>
    <slot />
  </SettingsCard>
</template>
