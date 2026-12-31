<script setup lang="ts">
// Step 3: the poster plan for the libraries, its design and overlays.
import { computed, onMounted, ref, watch } from 'vue'
import SectionCard from '@/components/ui/SectionCard.vue'
import UiButton from '@/components/ui/UiButton.vue'
import OverlayCheckNote from '@/components/common/OverlayCheckNote.vue'
import PlanPreview from './PlanPreview.vue'
import { PLAN_OPTIONS, planTouchesExisting, type PlanState, type SetupTitle } from './planModel'
import type { SetupState } from './setupState'

const props = defineProps<{ s: SetupState; st: PlanState; titles: SetupTitle[]; reading: boolean; mediuxWasOn: boolean; designOnly?: boolean }>()
const s = props.s
const st = props.st

interface Starter { id: string; name: string; description: string; installed: boolean; needs_version?: string | null; credit?: { author?: string }; community_author?: string | null; shape?: string; preview_url?: string | null; needs_person?: boolean }
const presets = ref<{ id: string; name?: string; options?: Record<string, any> }[]>([])
const starters = ref<Starter[]>([])
const startersError = ref('')
const startersLoading = ref(true)
const installing = ref('')

const options = computed(() => [
  ...(st.initialPlan === 'keep_current' ? [{ value: 'keep_current' as const, title: "Keep each library's current plan", desc: 'Your libraries use different plans. Nothing about them changes.' }] : []),
  ...PLAN_OPTIONS,
])

onMounted(async () => {
  try {
    presets.value = (await (await fetch(`${s.apiBase}/api/presets`)).json())?.uniformlogo?.presets || []
    if (!presets.value.some(p => p.id === st.presetId)) {
      st.presetId = (presets.value.find(p => p.id === 'simposter-main') || presets.value[0])?.id || ''
    }
  } catch { /* the design can be picked later in Settings, Library groups */ }
  try {
    const res = await fetch(`${s.apiBase}/api/overlay-starters`)
    if (!res.ok) throw new Error()
    starters.value = (await res.json())?.starters || []
  } catch {
    startersError.value = "Couldn't load the overlay starters. You can add them later in Designs."
  }
  startersLoading.value = false
})

const broken = ref<Set<string>>(new Set())
const picture = (x: Starter) => (x.preview_url && !broken.value.has(x.id) ? `${s.apiBase}/api/proxy-image?url=${encodeURIComponent(x.preview_url)}` : '')
// Posters and title cards apart: each kind only fits its own picture. (Thumb art ones are in Overlays.)
const hasTv = computed(() => s.picked.value.some(c => c.mediaType === 'tv') || s.settings.libraryGroups.value.some(g => g.mediaType === 'tv' && g.members.length))
const kinds = computed(() => [
  { shape: 'poster' as const, title: 'On posters', list: starters.value.filter(x => (x.shape || 'poster') === 'poster') },
  ...(hasTv.value && !props.designOnly ? [{ shape: 'card' as const, title: 'On title cards (episodes)', list: starters.value.filter(x => x.shape === 'card') }] : []),
].filter(k => k.list.length))
const ticked = (x: Starter) => (x.shape === 'card' ? st.cardOverlayIds : st.overlayIds).includes(x.id)
const setTicked = (x: Starter, on: boolean) => {
  const key = x.shape === 'card' ? 'cardOverlayIds' : 'overlayIds'
  st[key] = [...st[key].filter(i => i !== x.id), ...(on ? [x.id] : [])]
}
// The design's own overlays count too: a ticked one can land on top of them.
const allOverlays = computed(() => {
  const o = presets.value.find(p => p.id === st.presetId)?.options || {}
  return [...new Set<string>([...(o.overlay_config_ids || []), ...st.overlayIds])]
})

// A new install adds a ticked starter right away, so the preview can show it.
// A re-run adds it when you finish (Cancel changes nothing).
const toggleStarter = async (x: Starter, on: boolean) => {
  if (!on) {
    setTicked(x, false)
    return
  }
  if (!s.isRerun && !x.installed) {
    installing.value = x.id
    try {
      const res = await fetch(`${s.apiBase}/api/overlay-starters/${encodeURIComponent(x.id)}/install`, { method: 'POST' })
      if (!res.ok) throw new Error()
      x.installed = true
    } catch {
      startersError.value = `Couldn't add "${x.name}". You can add it later in Designs, Ready-made.`
      installing.value = ''
      return
    }
    installing.value = ''
  }
  setTicked(x, true)
}

// The previewed title stays put while the scan keeps adding newer ones.
const sampleKey = ref('')
// Titles the preview couldn't draw (a home recording without artwork), or that "Another title" left.
const passed = ref<string[]>([])
const sample = computed(() => {
  const stay = props.titles.find(t => t.key === sampleKey.value && !passed.value.includes(t.key))
  if (stay) return stay
  const left = props.titles.filter(t => !passed.value.includes(t.key))
  return left.find(t => !t.ownMode && !t.isTv && t.tmdbId) || left.find(t => !t.ownMode && !t.isTv) || left[0] || props.titles[0]
})
watch(() => sample.value?.key, k => { sampleKey.value = k || '' }, { immediate: true })
const another = () => { if (sample.value) passed.value = [...passed.value, sample.value.key] }
// Moves on by itself a few times, then says what went wrong.
const onFailed = () => { if (passed.value.length < 3 && props.titles.length > passed.value.length + 1) another() }

// The AURA tag the Aura app puts on posters it made, if the scan has seen it.
const aura = computed(() => {
  let label = ''
  let n = 0
  for (const t of props.titles) {
    const hit = t.serverId === 'plex-1' && t.labels.find(l => l.toLowerCase() === 'aura')
    if (hit) { label = hit; n++ }
  }
  return { label, n }
})
const auraOn = computed({
  get: () => !!st.auraLabel,
  set: v => { st.auraLabel = v ? aura.value.label : '' },
})

const noOverlays = computed(() => {
  const o = presets.value.find(p => p.id === st.presetId)?.options || {}
  return (st.plan === 'server_overlay' || st.plan === 'mediux_overlay') && !st.overlayIds.length
    && !o.overlay_config_ids?.length && !o.overlay_config_ids_below?.length
})
const newCreator = ref('')
const addCreator = () => {
  const name = newCreator.value.trim()
  newCreator.value = ''
  if (name && st.creators.length < 5 && !st.creators.some(c => c.toLowerCase() === name.toLowerCase())) st.creators = [...st.creators, name]
}
const usesMediux = computed(() => st.plan === 'mediux' || st.plan === 'mediux_overlay')

// A new install needs MediUX switched on for a preview (that sends nothing);
// switched back off when another plan is picked.
const wasOn = props.mediuxWasOn
const mediuxReady = ref(wasOn)
watch(usesMediux, async on => {
  if (s.isRerun || wasOn) return
  mediuxReady.value = false
  s.settings.mediux.value = { ...s.settings.mediux.value, enabled: on }
  await s.settings.save()
  mediuxReady.value = on
}, { immediate: true })
</script>

<template>
  <div class="ps">
    <div class="ps-main ob-form">
      <fieldset v-if="!designOnly" class="ps-set">
        <legend class="ps-sr">Poster plan</legend>
        <label v-for="o in options" :key="o.value" class="ob-choice" :class="{ selected: st.plan === o.value }">
          <input type="radio" name="ob-plan" :value="o.value" v-model="st.plan" />
          <span>{{ o.title }}<span class="ob-choice-desc">{{ o.desc }}</span></span>
        </label>
      </fieldset>

      <template v-if="!designOnly">
      <p v-if="planTouchesExisting(st.plan)" class="ob-info-box">
        This plan also changes the posters of titles you already have, after setup{{ s.connected.value.length > 1 ? ', on every server' : '' }}.
        You're asked to confirm before that's saved.
      </p>
      <p v-else-if="st.plan === 'design'" class="ob-hint-text">New titles get a poster by themselves. The posters you have now are left alone.</p>

      <label v-if="aura.n && st.plan !== 'server_overlay' && st.plan !== 'keep_current'" class="ob-choice">
        <input type="checkbox" v-model="auraOn" />
        <span>We found the label {{ aura.label }} on {{ aura.n }} {{ aura.n === 1 ? 'title' : 'titles' }} in Plex. Leave those posters as they are and only add overlays.
          <span class="ob-choice-desc">Saved as a label rule in Settings, Library groups. It also applies at the next library scan.</span>
        </span>
      </label>

      </template>

      <div>
        <label class="ob-label" for="ob-design">{{ !designOnly && (st.plan === 'mediux' || st.plan === 'mediux_overlay') ? 'Design (also fills MediUX gaps)' : 'Design' }}</label>
        <select id="ob-design" v-model="st.presetId" class="ob-input ps-select">
          <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          <option v-if="!presets.length" value="">No designs yet</option>
        </select>
        <p v-if="s.presetsError.value" class="ob-error">{{ s.presetsError.value }}</p>
      </div>

      <p v-if="noOverlays && !designOnly" class="ob-info-box" role="status">This design has no overlays yet. Tick one below, or your posters get none.</p>

      <div v-if="st.plan !== 'mediux'">
        <div class="ob-label">Overlays <span class="ob-optional">pick any, or none</span></div>
        <p v-if="startersLoading" class="ob-hint-text" role="status">Getting the overlay starters…</p>
        <section v-for="k in kinds" :key="k.shape" class="ps-kind">
          <h3>{{ k.title }}</h3>
          <div class="ps-starters" :class="{ wide: k.shape === 'card' }">
            <label v-for="x in k.list" :key="x.id" class="ps-card" :class="{ on: ticked(x), off: !!x.needs_version }" :title="x.description">
              <img v-if="picture(x)" :src="picture(x)" alt="" loading="lazy" @error="broken = new Set([...broken, x.id])" />
              <span v-else class="ps-nopic" aria-hidden="true">No picture</span>
              <span class="ps-row">
                <input type="checkbox" :checked="ticked(x)" :disabled="!!x.needs_version || installing === x.id"
                  @change="toggleStarter(x, ($event.target as HTMLInputElement).checked)" />
                <span class="ps-name">{{ x.name }}</span>
              </span>
              <span v-if="x.needs_version" class="ps-by">Needs {{ x.needs_version }}</span>
              <span v-else-if="installing === x.id" class="ps-by" role="status">Adding…</span>
              <span v-else-if="x.needs_person" class="ps-by">Pick the person later, in Overlays</span>
              <span v-else-if="x.credit?.author || x.community_author" class="ps-by">by {{ x.credit?.author || x.community_author }}</span>
            </label>
          </div>
          <p class="ob-hint-text">{{ k.shape === 'card' ? "New episodes get them. Episodes you have now get them when you run an overlay check. The preview shows posters only."
            : `They go on movie and show posters, not season posters.${s.isRerun ? " They're added when you finish, so the preview doesn't show new ones." : ''}` }}</p>
        </section>
        <p v-if="startersError" class="ob-hint-text" role="alert">{{ startersError }}</p>
      </div>

      <div v-if="usesMediux">
        <label class="ob-label" for="ob-creator">MediUX creators you like, best first (optional, up to 5)</label>
        <div v-if="st.creators.length" class="ps-chips">
          <UiButton v-for="(c, i) in st.creators" :key="c" size="sm" :aria-label="`Remove ${c}`" @click="st.creators = st.creators.filter((_, j) => j !== i)">{{ i + 1 }}. {{ c }} ×</UiButton>
        </div>
        <div v-if="st.creators.length < 5" class="ob-key-input-row">
          <input id="ob-creator" v-model="newCreator" class="ob-input" placeholder="MediUX user name" @keydown.enter.prevent="addCreator" />
          <UiButton :disabled="!newCreator.trim()" @click="addCreator">Add</UiButton>
        </div>
      </div>
    </div>

    <SectionCard v-if="!designOnly" class="ps-side" title="Preview on one of your titles">
      <PlanPreview v-if="sample && (!usesMediux || mediuxReady || s.isRerun)" :key="`${usesMediux}`" :s="s" :st="st" :title="sample" @failed="onFailed" />
      <p v-else class="ob-hint-text" role="status">{{ reading ? 'Reading your libraries. A preview shows here when the first titles are in.' : 'No titles to preview yet.' }}</p>
      <UiButton v-if="titles.length > 1" size="sm" class="ps-another" @click="another">Another title</UiButton>
      <OverlayCheckNote v-if="st.plan !== 'mediux'" :ids="allOverlays" :title-key="sample?.key" :reading="reading || !sample?.tmdbId" />
    </SectionCard>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
.ps { display: flex; flex-wrap: wrap; gap: var(--space-6); align-items: flex-start; }
.ps-main { flex: 3 1 360px; min-width: 0; }
/* Stays in view, so each tick shows on the preview. */
.ps-side { flex: 2 1 260px; min-width: 0; position: sticky; top: 0; }
@media (max-width: 900px) { .ps-side { position: static; } }
.ps-set { border: 0; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-2); }
.ps-another { margin-top: var(--space-2); }
.ps-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.ps-select { appearance: auto; background: var(--surface-soft); }
.ps-starters { display: grid; grid-template-columns: repeat(auto-fill, minmax(116px, 1fr)); gap: var(--space-3); max-height: 520px; overflow-y: auto; padding: 2px; }
/* Title cards are wide, so fewer fit in a row. */
.ps-starters.wide { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); max-height: 340px; }
.ps-starters.wide img, .ps-starters.wide .ps-nopic { aspect-ratio: 16 / 9; }
.ps-kind + .ps-kind { margin-top: var(--space-5); }
.ps-kind h3 { margin: var(--space-2) 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
.ps-card { position: relative; display: flex; flex-direction: column; gap: 2px; padding: 6px; border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface-soft); cursor: pointer; }
.ps-card:hover { border-color: var(--accent); }
.ps-card.on { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.ps-card.off { opacity: 0.6; cursor: default; }
.ps-card:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
.ps-row { display: flex; align-items: flex-start; gap: 6px; margin-top: 6px; }
.ps-card input { flex: none; width: 18px; height: 18px; margin: 0; accent-color: var(--accent); }
.ps-card img, .ps-nopic { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 6px; background: var(--surface); }
.ps-nopic { display: grid; place-items: center; font-size: var(--fs-meta); color: var(--text-secondary); }
.ps-name { min-width: 0; font-size: var(--fs-small); font-weight: 600; line-height: 1.3; color: var(--text-primary); overflow-wrap: anywhere; }
.ps-by { font-size: var(--fs-meta); color: var(--text-secondary); }
.ps-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
</style>
