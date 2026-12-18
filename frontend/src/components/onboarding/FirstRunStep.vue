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

type Plan = { titles: number; servers: string[]; preset_overlays: number; loaded: boolean }
const plans = reactive<Record<string, Plan>>({})

const groups = computed(() => settings.libraryGroups.value.filter(g => g.members.length > 0))

const load = async () => {
  for (const g of groups.value) {
    plans[g.id] = { titles: 0, servers: [], preset_overlays: 0, loaded: false }
    try {
      const res = await fetch(`${apiBase}/api/first-run/plan?group_id=${encodeURIComponent(g.id)}&preset_id=${encodeURIComponent(props.presetId)}`)
      if (res.ok) {
        const d = await res.json()
        plans[g.id] = { titles: d.titles, servers: d.servers, preset_overlays: d.preset_overlays, loaded: true }
      }
    } catch { /* counts are informational */ }
    if (!choices.value[g.id]) choices.value = { ...choices.value, [g.id]: 'new_only' }
  }
}
onMounted(load)

const set = (id: string, mode: FirstRunMode) => { choices.value = { ...choices.value, [id]: mode } }
const picked = (id: string): FirstRunMode => choices.value[id] || 'new_only'
const overlaysOk = (id: string) => (plans[id]?.preset_overlays ?? 0) > 0
const typeLabel = (t: string) => (t === 'tv' ? 'shows' : 'movies')

const OPTIONS: { mode: FirstRunMode; title: string; desc: string }[] = [
  { mode: 'new_only', title: 'New titles only', desc: "Nothing that's already there is touched. Posters are made for titles added later." },
  { mode: 'full', title: 'Make posters for everything', desc: "Runs a Batch Edit with your preset on every title and replaces the posters on every server in the group." },
  { mode: 'overlay_only', title: 'Overlays on the current posters', desc: "Keeps each title's own poster (from Kometa, Aura or anything else) and draws only your preset's overlays on it. Sets these titles to Overlay only." },
]
</script>

<template>
  <div class="ob-form">
    <p class="ob-hint-text" style="margin-top: 0;">
      This starts after you finish setup and runs in the background; you can keep using Simposter.
      Large libraries take a while. The preset is <strong>{{ presetId || 'not chosen' }}</strong>.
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
        On {{ plans[g.id]!.servers.join(', ') }}
      </div>
      <div
        v-for="o in OPTIONS"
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
            <template v-if="o.mode === 'overlay_only' && !overlaysOk(g.id)"> (Your preset has no overlays; add some on the previous steps.)</template>
          </div>
        </span>
      </div>
    </div>

    <p v-if="!groups.length" class="ob-hint-text">There are no library groups, so there is nothing to run.</p>
    <p class="ob-hint-text">
      The count is what has been scanned so far. The run waits for the library scan to finish first.
      Titles set to Overlay only stay that way; new titles still get a full poster.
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
