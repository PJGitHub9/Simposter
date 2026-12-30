<script setup lang="ts">
// The header of the library pages: one h1, a one-line summary (how many, on
// which servers, the library's default plan) and a link to its settings.
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import PageHeader from '@/components/ui/PageHeader.vue'
import { useSettingsStore } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { libraryLabel } from '@/services/libraryLabel'
import { MODE_LABELS, type PosterMode } from '@/services/posterModes'

const props = defineProps<{
  // Left out: the library's own name.
  title?: string
  mediaType: 'movie' | 'tv'
  // Left out while loading.
  count?: number | null
  noun: string
  // "movie" for "1 movie"; `noun` is the plural.
  nounOne: string
  showDefault?: boolean
  // For lists that don't cover every server of the library (collections).
  noServers?: boolean
  note?: string
}>()

const route = useRoute()
const settings = useSettingsStore()

const libraryId = computed(() => (route.query.library as string) || '')
const serverId = computed(() => (route.query.server as string) || 'plex-1')
const group = computed(() => (settings.libraryGroups.value || []).find(g => g.mediaType === props.mediaType
  && (g.members || []).some(m => m.serverId === serverId.value && String(m.libraryId) === libraryId.value)))
const name = computed(() => group.value?.name
  || (libraryId.value ? libraryLabel(libraryId.value) : props.mediaType === 'tv' ? 'TV Shows' : 'Movies'))

const list = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}` : xs[0] || '')

const summary = computed(() => {
  const ids = group.value?.members.map(m => m.serverId) || (libraryId.value ? [serverId.value] : [])
  const servers = props.noServers ? '' : list([...new Set(ids.map(id => mediaServerLabel(id, settings.mediaServers.value)))])
  const parts: string[] = []
  const on = servers ? ` on ${servers}` : ''
  const what = props.count == null ? '' : `${props.count.toLocaleString()} ${props.count === 1 ? props.nounOne : props.noun}${on}`
  const lib = props.title && libraryId.value ? `${name.value}: ` : ''
  if (what) parts.push(`${lib}${what}.`)
  else if (servers) parts.push(`${lib}${servers}.`)
  if (props.showDefault) {
    const mode = (group.value?.posterModeDefault || 'full') as PosterMode
    parts.push(`Library default: ${MODE_LABELS[mode] || MODE_LABELS.full}.`)
  }
  if (props.note) parts.push(props.note)
  return parts.join(' ')
})
</script>

<template>
  <PageHeader flush :title="title || name">
    <template v-if="$slots.title" #title><slot name="title" /></template>
    <template #subtitle>
      {{ summary }}
      <RouterLink class="settings-link" :to="{ path: '/settings', query: { tab: 'libraries', ...(group ? { group: group.id } : {}) } }">Library settings</RouterLink>
    </template>
    <template v-if="$slots.actions" #actions><slot name="actions" /></template>
  </PageHeader>
</template>

<style scoped>
.settings-link { margin-left: var(--space-2); color: var(--accent); white-space: nowrap; }
.settings-link:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
:root[data-theme='light'] .settings-link { color: color-mix(in srgb, var(--accent) 65%, black); }
</style>
