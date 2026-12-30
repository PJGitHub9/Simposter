<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useHealth } from '@/composables/useHealth'
import { useActivity } from '@/stores/activity'
import { useSettingsStore } from '@/stores/settings'
import { useServerless } from '@/composables/useServerless'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { getApiBase } from '@/services/apiBase'
import { APP_VERSION } from '@/version'

const settings = useSettingsStore()
const { serverless } = useServerless()
const health = useHealth()
const { jobs } = useActivity()

interface Server { id: string; name: string; type: string; state: 'up' | 'down' | 'unknown' }
const plex = ref('unknown')
const others = ref<{ server_id: string; type: string; status: string }[]>([])
const asked = ref(false)
let timer: ReturnType<typeof setInterval> | null = null

const TYPES: Record<string, string> = { plex: 'Plex', jellyfin: 'Jellyfin', emby: 'Emby', silo: 'Silo' }

const servers = computed<Server[]>(() => {
  const label = (id: string) => mediaServerLabel(id, settings.mediaServers.value)
  const list: Server[] = []
  if (plex.value !== 'unconfigured' && settings.plexActive.value) {
    list.push({ id: 'plex-1', name: label('plex-1'), type: 'Plex', state: plex.value as Server['state'] })
  }
  for (const s of settings.mediaServers.value) {
    if (!s.enabled || s.id === 'plex-1') continue
    const found = others.value.find(o => o.server_id === s.id)
    if (!found && s.type === 'plex') continue
    list.push({ id: s.id, name: label(s.id), type: TYPES[s.type] || s.type, state: (found?.status as Server['state']) || 'unknown' })
  }
  return list
})

const running = computed(() => jobs.value.filter(j => j.state === 'running'))

async function check() {
  if (serverless.value) return
  const get = async (path: string) => {
    const res = await fetch(`${getApiBase()}${path}`)
    if (!res.ok) throw new Error()
    return res.json()
  }
  await Promise.allSettled([
    get('/api/plex-status').then(d => { plex.value = d.status }),
    get('/api/media-server/status').then(d => { others.value = d.servers || [] }),
  ])
  asked.value = true
}

onMounted(async () => {
  if (!settings.loaded.value) await settings.load()
  void health.refresh()
  void check()
  timer = setInterval(() => { if (!document.hidden) { void check(); void health.refresh() } }, 30000)
})
onBeforeUnmount(() => { if (timer) clearInterval(timer) })
</script>

<template>
  <div class="page">
    <PageHeader title="Status" subtitle="Is Simposter healthy, and what is it doing now." flush>
      <template #actions><router-link class="btn" to="/system/logs">Make a debug package</router-link></template>
    </PageHeader>

    <SectionCard title="Needs attention">
      <ul v-if="health.items.value.length">
        <li v-for="item in health.items.value" :key="item.id">
          <StatusBadge :tone="item.level === 'error' ? 'danger' : item.level === 'info' ? 'neutral' : 'warning'">{{ item.level === 'error' ? 'Error' : item.level === 'info' ? 'Info' : 'Warning' }}</StatusBadge>
          <div class="text">
            <strong>{{ item.title }}</strong>
            <p>{{ item.text }}</p>
          </div>
          <router-link v-if="item.to" class="btn" :to="item.to" :aria-label="`Open: ${item.title}`">Open</router-link>
        </li>
      </ul>
      <p v-else-if="health.loaded.value" class="quiet">Nothing needs attention.</p>
      <p v-else class="quiet">Checking…</p>
    </SectionCard>

    <SectionCard title="Media servers">
      <template v-if="!serverless" #actions><UiButton size="sm" variant="ghost" @click="check">Check again</UiButton></template>
      <p v-if="serverless" class="quiet">No media server is set up. Designs and the Poster API work without one. <router-link to="/settings?tab=media-servers">Add a server</router-link></p>
      <ul v-else-if="servers.length">
        <li v-for="s in servers" :key="s.id">
          <div class="text">
            <strong>{{ s.name }}</strong>
            <p v-if="s.name !== s.type">{{ s.type }}</p>
          </div>
          <StatusBadge dot :tone="s.state === 'up' ? 'success' : s.state === 'down' ? 'danger' : 'neutral'">
            {{ s.state === 'up' ? 'Online' : s.state === 'down' ? 'Unreachable' : asked ? 'Unknown' : 'Checking' }}
          </StatusBadge>
        </li>
      </ul>
      <p v-else class="quiet">No media server is switched on.</p>
    </SectionCard>

    <SectionCard title="Running now">
      <template v-if="!serverless" #actions><router-link class="btn" to="/system/tasks">All tasks</router-link></template>
      <ul v-if="running.length">
        <li v-for="j in running" :key="j.id">
          <div class="text">
            <strong>{{ j.label }}</strong>
            <p v-if="j.total">{{ j.done.toLocaleString() }} of {{ j.total.toLocaleString() }}</p>
            <p v-if="j.current">{{ j.current }}</p>
          </div>
          <progress v-if="j.total" :value="j.done" :max="j.total" :aria-label="`${j.label} progress`"></progress>
          <StatusBadge v-else tone="info">Running</StatusBadge>
        </li>
      </ul>
      <p v-else class="quiet">Nothing is running.</p>
    </SectionCard>

    <p class="quiet">Simposter {{ APP_VERSION }} · <router-link to="/system/updates">Updates</router-link></p>
  </div>
</template>

<style scoped>
.page { display: flex; flex-direction: column; gap: var(--space-4); }
ul { list-style: none; margin: 0; padding: 0; }
li { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); padding: var(--space-3) 0; }
li + li { border-top: 1px solid var(--border); }
.text { flex: 1 1 200px; min-width: 0; overflow-wrap: anywhere; }
strong { font-size: var(--fs-body); font-weight: 500; color: var(--text-primary); }
p { margin: 2px 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.quiet { margin: 0; }
a { color: var(--accent); }
.btn { display: inline-flex; align-items: center; min-height: 30px; padding: 0 12px; border: 1px solid var(--border); border-radius: var(--radius-md); font-size: var(--fs-small); color: var(--text-primary); text-decoration: none; }
.btn:hover { border-color: var(--accent); }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
progress { width: 160px; accent-color: var(--accent); }
</style>
