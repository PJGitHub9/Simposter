<script setup lang="ts">
// Setup wizard step: what to do with the titles already in each library group.
// The choice only runs after Finish (OnboardingModal starts it), in the
// background, as one Batch Edit per group (backend/first_run.py).
import { computed, onMounted, reactive } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'

export type FirstRunMode = 'new_only' | 'full' | 'overlay_only'

const props = defineProps<{ presetId: string }>()
const choices = defineModel<Record<string, FirstRunMode>>('choices', { required: true })

const settings = useSettingsStore()
const apiBase = getApiBase()

// v1.9.139: each library's own poster plan decides what a first run can do.
type Plan = { titles: number; servers: string[]; preset_overlays: number; loaded: boolean; source: string; modes: FirstRunMode[]; presetName: string }
const plans = reactive<Record<string, Plan>>({})

const groups = computed(() => settings.libraryGroups.value.filter(g => g.members.length > 0))

const load = async () => {
  for (const g of groups.value) {
    plans[g.id] = { titles: 0, servers: [], preset_overlays: 0, loaded: false, source: 'design', modes: ['new_only', 'full', 'overlay_only'], presetName: '' }
    try {
      const res = await fetch(`${apiBase}/api/first-run/plan?group_id=${encodeURIComponent(g.id)}&preset_id=${encodeURIComponent(props.presetId)}`)
      if (res.ok) {
        const d = await res.json()
        plans[g.id] = { titles: d.titles, servers: d.servers, preset_overlays: d.preset_overlays, loaded: true,
          source: d.poster_source || 'design', modes: d.modes || ['new_only'], presetName: d.preset_name || '' }
        // A choice the library's plan can't run goes back to new titles only.
        if (choices.value[g.id] && !plans[g.id]!.modes.includes(choices.value[g.id]!)) set(g.id, 'new_only')
      }
    } catch { /* counts are informational */ }
    if (!choices.value[g.id]) choices.value = { ...choices.value, [g.id]: 'new_only' }
  }
}
onMounted(load)

const set = (id: string, mode: FirstRunMode) => { choices.value = { ...choices.value, [id]: mode } }
const picked = (id: string): FirstRunMode => choices.value[id] || 'new_only'
const overlaysOk = (id: string) => (plans[id]?.preset_overlays ?? 0) > 0
const offered = (id: string) => OPTIONS.filter(o => (plans[id]?.modes || ['new_only']).includes(o.mode))
const sourceNote = (id: string) => plans[id]?.source === 'mediux'
  ? 'This library gets its posters from MediUX, so nothing is made now. Batch Edit > Import from MediUX can do the titles already there.'
  : plans[id]?.source === 'server' && (plans[id]?.modes || []).length < 2
    ? "This library keeps the server's posters, so nothing is made now." : ''
const typeLabel = (t: string) => (t === 'tv' ? 'shows' : 'movies')

const OPTIONS: { mode: FirstRunMode; title: string; desc: string }[] = [
  { mode: 'new_only', title: 'New titles only', desc: "Nothing that's already there is touched. Titles added later get posters in the libraries with Auto-send on." },
  { mode: 'full', title: 'Make posters for everything', desc: "Makes a poster for every title with this library's preset, on every server in the group." },
  { mode: 'overlay_only', title: 'Overlays on the current posters', desc: "Keeps each title's own poster (from Kometa, Aura or anything else) and draws only the preset's overlays on it. Sets these titles to Server's poster + overlays." },
]
</script>

<template>
  <div class="ob-form">
    <p class="ob-hint-text" style="margin-top: 0;">
      This starts after you finish setup and runs in the background; you can keep using Simposter.
      Each library uses the preset from its own settings.
    </p>

    <div v-for="g in groups" :key="g.id" class="ob-server-form fr-card">
      <div class="fr-head">
        <span class="fr-name">{{ g.name || 'Library' }}</span>
        <span class="ob-optional">
          <template v-if="plans[g.id]?.loaded">{{ plans[g.id]!.titles }} {{ typeLabel(g.mediaType) }}</template>
          <template v-else>counting…</template>
        </span>
      </div>
      <div v-if="plans[g.id]?.servers?.length" class="ob-hint-text" style="margin-top: 0;">
        On {{ plans[g.id]!.servers.join(', ') }}<template v-if="plans[g.id]?.presetName"> · Preset: {{ plans[g.id]!.presetName }}</template>
      </div>
      <p v-if="sourceNote(g.id)" class="ob-hint-text" style="margin-top: 0;">{{ sourceNote(g.id) }}</p>
      <div
        v-for="o in offered(g.id)"
        :key="o.mode"
        class="ob-lib-row"
        :class="{ selected: picked(g.id) === o.mode, disabled: o.mode === 'overlay_only' && !overlaysOk(g.id) }"
        @click="!(o.mode === 'overlay_only' && !overlaysOk(g.id)) && set(g.id, o.mode)"
      >
        <span class="ob-checkbox radio" :class="{ checked: picked(g.id) === o.mode }">{{ picked(g.id) === o.mode ? '✓' : '' }}</span>
        <span class="ob-row-body">
          <span class="ob-row-title">{{ o.title }}</span>
          <div class="ob-row-desc">
            {{ o.desc }}
            <template v-if="o.mode === 'overlay_only' && !overlaysOk(g.id)"> (This preset has no overlays.)</template>
          </div>
        </span>
      </div>
    </div>

    <p v-if="!groups.length" class="ob-hint-text">There are no library groups, so there is nothing to run.</p>
    <p class="ob-hint-text">
      The count is what has been scanned so far. The run waits for the library scan to finish first.
      Titles set to Server's poster + overlays stay that way; new titles still get a full poster.
    </p>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.fr-card { gap: 8px; }
.fr-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.fr-name { font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .fr-name { color: var(--text-primary); }
</style>
