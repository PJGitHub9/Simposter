<script setup lang="ts">
// Step 4: pick up to three titles, see them, and send only those (or skip).
import { titleYear } from '@/utils/titleYear'
import { computed, reactive, ref } from 'vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import PlanPreview from './PlanPreview.vue'
import { posterUrl, type PlanState, type Preview, type SetupTitle } from './planModel'
import type { SetupState } from './setupState'

const props = defineProps<{
  s: SetupState
  st: PlanState
  titles: SetupTitle[]
  reading: boolean
  results: Record<string, { ok: boolean; message: string }>
  locked: boolean
}>()
const picked = defineModel<SetupTitle[]>('picked', { required: true })
const backup = defineModel<boolean>('backup', { required: true })
const backupTitleCards = defineModel<boolean>('backupTitleCards', { required: true })
const previews = reactive<Record<string, Preview | null>>({})
const query = ref('')
const id = (t: SetupTitle) => `${t.groupId}:${t.key}`
const isPicked = (t: SetupTitle) => picked.value.some(p => id(p) === id(t))
const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  return props.titles.filter(t => !q || t.title.toLowerCase().includes(q)).slice(0, 12)
})
const toggle = (t: SetupTitle) => {
  if (isPicked(t)) picked.value = picked.value.filter(p => id(p) !== id(t))
  else if (picked.value.length < 3) picked.value = [...picked.value, t]
}
const ready = (t: SetupTitle, p: Preview | null) => { previews[id(t)] = p }
const hideBroken = (e: Event) => { (e.target as HTMLImageElement).style.visibility = 'hidden' }
defineExpose({ previews })
</script>

<template>
  <div class="ts ob-form">
    <template v-if="!locked">
      <div v-if="titles.length">
        <label class="ob-label" for="ob-find">Pick up to 3 titles ({{ picked.length }} picked)</label>
        <input id="ob-find" v-model="query" class="ob-input" type="search" placeholder="Search your titles" />
      </div>
      <p v-else class="ob-hint-text" role="status">{{ reading ? 'Reading your libraries. Titles show here as they come in. You can also skip this step.' : 'No titles were found. You can finish now.' }}</p>
      <div class="ts-grid">
        <label v-for="t in shown" :key="id(t)" class="ts-card" :class="{ selected: isPicked(t), off: !isPicked(t) && picked.length >= 3 }">
          <input type="checkbox" :checked="isPicked(t)" :disabled="!isPicked(t) && picked.length >= 3" @change="toggle(t)" />
          <img :src="posterUrl(t)" alt="" loading="lazy" @error="hideBroken" />
          <span>{{ titleYear(t.title, t.year) }}</span>
        </label>
      </div>
    </template>

    <div v-if="picked.length" class="ts-previews">
      <SectionCard v-for="t in picked" :key="id(t)">
        <PlanPreview :s="s" :st="st" :title="t" @ready="ready(t, $event)" />
        <p v-if="results[id(t)]" class="ts-result" role="status">
          <StatusBadge :tone="results[id(t)]!.ok ? 'success' : 'danger'">{{ results[id(t)]!.ok ? 'Sent' : 'Not sent' }}</StatusBadge>
          {{ results[id(t)]!.message }}
        </p>
      </SectionCard>
    </div>

    <template v-if="!locked">
      <label class="ob-choice">
        <input type="checkbox" v-model="backup" />
        <span>Back up the artwork your servers have now
          <span class="ob-choice-desc">Saves every library's posters, season posters, logos, backdrops and other artwork, so you can put any of it back from Backup and restore. When you send, sending waits for the backup, which can take a long time on a large library.</span>
        </span>
      </label>
      <label v-if="backup" class="ob-choice">
        <input type="checkbox" v-model="backupTitleCards" />
        <span>Include episode title cards in the backup</span>
      </label>
    </template>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.ts-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: var(--space-2); }
.ts-card { position: relative; display: flex; flex-direction: column; gap: 4px; padding: 6px; border: 1px solid var(--border); border-radius: var(--radius-md); cursor: pointer; font-size: var(--fs-caption); color: var(--text-primary); min-width: 0; }
.ts-card.selected { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, transparent); }
.ts-card.off { opacity: 0.5; cursor: default; }
.ts-card:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
.ts-card input { position: absolute; top: 10px; left: 10px; width: 18px; height: 18px; accent-color: var(--accent); }
.ts-card img { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: var(--surface-soft); }
.ts-card span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ts-previews { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: var(--space-3); }
.ts-result { margin: var(--space-2) 0 0; font-size: var(--fs-small); color: var(--text-secondary); overflow-wrap: anywhere; }
</style>
