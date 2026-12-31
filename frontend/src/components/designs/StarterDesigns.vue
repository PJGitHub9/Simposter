<script setup lang="ts">
// The starter poster and title card designs (presets): the same bundle as
// "Import Simposter defaults" on the designs pages. Adding one never replaces
// a preset you have; replacing asks first.
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { computed, onMounted, ref } from 'vue'
import { getApiBase } from '@/services/apiBase'
import { confirmDialog } from '@/composables/useConfirm'
import { useNotification } from '@/composables/useNotification'
import { templateLabel } from '@/services/templateNames'
import UiButton from '@/components/ui/UiButton.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'

interface Starter { id?: string; name: string; options: Record<string, unknown>; season_options?: Record<string, unknown> }
type Bundle = Record<string, { presets?: Starter[] }>

const apiBase = getApiBase()
const { success, error: showError } = useNotification()
const bundle = ref<Bundle>({})
const mine = ref<Record<string, { presets: Array<{ id: string }> }>>({})
const loading = ref(true)
const failed = ref(false)
const busy = ref('')

const ORDER = ['uniformlogo', 'titlecard']
const groups = computed(() => Object.entries(bundle.value)
  .filter(([id, block]) => !id.startsWith('_') && block?.presets?.length)
  .sort(([a], [b]) => ((ORDER.indexOf(a) + 1) || 99) - ((ORDER.indexOf(b) + 1) || 99))
  .map(([id, block]) => ({ id, presets: block.presets! })))
const installed = (templateId: string, p: Starter) => !!mine.value[templateId]?.presets?.some(x => x.id === p.id)

const fetchJson = async (path: string) => {
  const res = await fetch(`${apiBase}${path}`)
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}
const load = async (refresh = false) => {
  loading.value = true
  failed.value = false
  try {
    const [starters, have] = await Promise.all([
      fetchJson(`/api/presets/default-template${refresh ? '?refresh=true' : ''}`),
      fetchJson('/api/presets?include_thumb=1'),
    ])
    bundle.value = starters
    mine.value = have
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}
onMounted(() => load())

const add = async (templateId: string, p: Starter) => {
  const replace = installed(templateId, p)
  if (replace && !await confirmDialog({
    title: `Replace "${p.name}" with the starter version?`,
    message: 'Any changes you made to this design are lost. Posters already sent are not changed.',
    confirmLabel: 'Replace',
    danger: true,
  })) return
  busy.value = `${templateId}:${p.name}`
  try {
    const res = await fetch(`${apiBase}/api/presets/import${replace ? '' : '?keep_existing=true'}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // The overlays, images and fonts the bundle carries go with it.
      body: JSON.stringify({
        ...Object.fromEntries(Object.entries(bundle.value).filter(([k]) => k.startsWith('_'))),
        [templateId]: { presets: [p] },
      }),
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    mine.value = await fetchJson('/api/presets?include_thumb=1')
    success(replace ? `Replaced "${p.name}"` : `Added "${p.name}"`)
  } catch (e) {
    showError(e instanceof Error ? e.message : 'Could not add the design')
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <section class="sd" aria-labelledby="sd-title">
    <div class="sd-head">
      <div>
        <h2 id="sd-title">Ready-made designs</h2>
        <p>Ready-made designs for posters, title cards and other art.</p>
      </div>
      <UiButton size="sm" variant="ghost" :disabled="loading" @click="load(true)">Check for new</UiButton>
    </div>
    <LoadingBlock v-if="loading" label="Loading ready-made designs" kind="posters" :count="8" />
    <p v-else-if="failed">The starter designs couldn't be loaded. Check for new to try again.</p>
    <p v-else-if="!groups.length">No starter designs available.</p>
    <template v-for="g in loading ? [] : groups" :key="g.id">
      <h3>{{ templateLabel(g.id) }}</h3>
      <ul>
        <li v-for="p in g.presets" :key="p.name">
          <span class="sd-name">{{ p.name }}</span>
          <StatusBadge v-if="installed(g.id, p)" tone="success">Added</StatusBadge>
          <UiButton size="sm" :variant="installed(g.id, p) ? 'ghost' : 'secondary'" :busy="busy === `${g.id}:${p.name}`" :disabled="!!busy"
            :aria-label="`${installed(g.id, p) ? 'Replace' : 'Add'} ${p.name}`" @click="add(g.id, p)">
            {{ installed(g.id, p) ? 'Replace' : 'Add' }}
          </UiButton>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.sd { padding: var(--space-4) var(--space-5); background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); }
.sd-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: var(--space-2); }
h2 { margin: 0; font-size: var(--fs-lead); color: var(--text-primary); }
h3 { margin: var(--space-4) 0 var(--space-1); font-size: var(--fs-small); color: var(--text-primary); }
p { margin: var(--space-1) 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
ul { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr)); gap: var(--space-2); }
li { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-2) var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md); }
.sd-name { flex: 1; min-width: 0; overflow-wrap: anywhere; font-size: var(--fs-small); color: var(--text-primary); }
</style>
