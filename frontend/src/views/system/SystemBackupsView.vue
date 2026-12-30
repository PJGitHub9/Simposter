<script setup lang="ts">
import { computed, onMounted } from 'vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import FullDbBackup from '@/components/settings/FullDbBackup.vue'
import JsonBackup from '@/components/system/JsonBackup.vue'
import { useSettingsStore } from '@/stores/settings'
import { useServerless } from '@/composables/useServerless'
import { mediaServerLabel } from '@/services/mediaServerLabel'

const settings = useSettingsStore()
const { serverless } = useServerless()
onMounted(() => { if (!settings.loaded.value) settings.load() })

// One artwork backup page per library of each server.
const artwork = computed(() => (settings.libraryGroups.value || []).map(g => ({
  id: g.id,
  name: g.name || g.members[0]?.libraryName || 'Unnamed library',
  links: g.members.map(m => ({
    key: `${m.serverId}:${m.libraryId}`,
    label: mediaServerLabel(m.serverId, settings.mediaServers.value),
    to: {
      name: 'backup',
      query: {
        library: m.libraryId,
        ...(m.serverId === 'plex-1' ? {} : { server: m.serverId }),
        type: g.mediaType === 'tv' ? 'tv-show' : 'movie',
      },
    },
  })),
})).filter(g => g.links.length))
</script>

<template>
  <div class="page">
    <PageHeader title="Backups" subtitle="Copies of the database, your settings and your libraries' artwork." flush />

    <FullDbBackup />
    <JsonBackup />

    <SectionCard v-if="!serverless" title="Library artwork" description="Copies of the posters and other art on your servers. Each library has its own backup page.">
      <ul v-if="artwork.length">
        <li v-for="g in artwork" :key="g.id">
          <strong>{{ g.name }}</strong>
          <span class="links">
            <router-link v-for="l in g.links" :key="l.key" :to="l.to" :aria-label="`Artwork backup of ${g.name} on ${l.label}`">{{ l.label }}</router-link>
          </span>
        </li>
      </ul>
      <p v-else>No libraries yet. Add them in <router-link to="/settings?tab=libraries">Settings, Library groups</router-link>.</p>
    </SectionCard>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: var(--space-4); }
.page > :deep(.section) { margin: 0; }
ul { list-style: none; margin: 0; padding: 0; }
li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); padding: var(--space-3) 0; font-size: var(--fs-body); color: var(--text-primary); }
li + li { border-top: 1px solid var(--border); }
strong { font-weight: 500; }
.links { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.links a { padding: 6px 12px; border: 1px solid var(--border); border-radius: var(--radius-sm); font-size: var(--fs-small); color: var(--text-primary); text-decoration: none; }
.links a:hover { border-color: var(--accent); }
a { color: var(--accent); }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
p { margin: 0; font-size: var(--fs-small); color: var(--text-secondary); }
</style>
