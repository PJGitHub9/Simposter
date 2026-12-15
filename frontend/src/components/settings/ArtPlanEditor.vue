<script setup lang="ts">
// A library's artwork plan (v1.9.93, backend/art_plan.py): what Simposter
// sends on its own for each piece, where it comes from and what it's drawn
// with. Edits a copy and emits the whole plan.
import { computed } from 'vue'
import type { ArtPiece, ArtPlan } from '@/stores/settings'

type Ref = { id: string; name?: string }
const props = defineProps<{
  modelValue: ArtPlan
  isTv: boolean
  // Poster presets, ids "template:preset".
  posterPresets: Ref[]
  thumbPresets: Ref[]
  cardPresets: Ref[]
}>()
const emit = defineEmits<{ (e: 'update:modelValue', plan: ArtPlan): void }>()

const plan = computed(() => props.modelValue)
type PieceKey = 'poster' | 'season' | 'thumb' | 'backdrop' | 'titlecard'

function set(patch: Partial<ArtPlan>) {
  emit('update:modelValue', { ...plan.value, ...patch })
}
function setPiece(key: PieceKey, patch: Partial<ArtPiece>) {
  set({ [key]: { ...plan.value[key], ...patch } } as Partial<ArtPlan>)
}

// "template:preset" <-> {templateId, presetId}
function joined(t?: string | null, p?: string | null): string {
  return p ? `${t || 'uniformlogo'}:${p}` : ''
}
function split(v: string): [string | null, string | null] {
  if (!v) return [null, null]
  const i = v.indexOf(':')
  return i < 0 ? ['uniformlogo', v] : [v.slice(0, i), v.slice(i + 1)]
}
function val(e: Event): string {
  return (e.target as HTMLSelectElement).value
}

const poster = computed(() => plan.value.poster)
const mediuxPoster = computed(() => poster.value.source === 'mediux')
const posterValue = computed(() => joined(poster.value.templateId, poster.value.presetId))
const overlayValue = computed(() => joined(poster.value.overlayTemplateId, poster.value.overlayPresetId))
const waitingValue = computed(() => poster.value.waiting === 'design'
  ? joined(poster.value.waitingTemplateId || poster.value.templateId, poster.value.waitingPresetId || poster.value.presetId)
  : 'server')

function onPosterSource(v: string) {
  const next: ArtPlan = { ...plan.value, poster: { ...poster.value, source: v } }
  if (v === 'design') next.poster.overlays = false
  // Title cards follow the poster's MediUX choice for now.
  const tc = plan.value.titlecard
  if (v === 'mediux' && tc.source !== 'mediux') {
    next.titlecard = { ...tc, source: 'mediux', auto: true, waiting: tc.presetId ? 'design' : 'server' }
  } else if (v !== 'mediux' && tc.source === 'mediux') {
    next.titlecard = { ...tc, source: 'design', auto: false }
  }
  emit('update:modelValue', next)
}
function onPosterPreset(v: string) {
  const [t, p] = split(v)
  setPiece('poster', { templateId: t, presetId: p })
}
// Overlays always name their preset (the design preset is offered first).
function onOverlays(v: string) {
  if (v === 'off') { setPiece('poster', { overlays: false }); return }
  const [t, p] = split(v)
  setPiece('poster', { overlays: true, overlayTemplateId: t, overlayPresetId: p })
}
const overlaySelect = computed(() => !poster.value.overlays ? 'off' : (overlayValue.value || posterValue.value || 'off'))
function onWaiting(v: string) {
  if (v === 'server') { setPiece('poster', { waiting: 'server' }); return }
  const [t, p] = split(v)
  setPiece('poster', { waiting: 'design', waitingTemplateId: t, waitingPresetId: p })
}

const card = computed(() => plan.value.titlecard)
function onCardSource(v: string) {
  setPiece('titlecard', { source: v })
}
function onCardWaiting(v: string) {
  setPiece('titlecard', v ? { waiting: 'design', presetId: v } : { waiting: 'server' })
}
</script>

<template>
  <div class="art-plan">
    <!-- What goes out on its own -->
    <div class="ap-block">
      <span class="ap-head">Send automatically for new titles</span>
      <div class="ap-checks">
        <label class="ap-check"><input type="checkbox" :checked="poster.auto !== false" @change="setPiece('poster', { auto: ($event.target as HTMLInputElement).checked })" /> Poster</label>
        <label class="ap-check"><input type="checkbox" :checked="!!plan.thumb.auto" :disabled="plan.thumb.source === 'server'" @change="setPiece('thumb', { auto: ($event.target as HTMLInputElement).checked })" /> Thumb art</label>
        <label class="ap-check"><input type="checkbox" :checked="!!plan.backdrop.auto" :disabled="plan.backdrop.source === 'server'" @change="setPiece('backdrop', { auto: ($event.target as HTMLInputElement).checked })" /> Backdrop</label>
        <label v-if="isTv" class="ap-check"><input type="checkbox" :checked="!!card.auto" :disabled="card.source !== 'design'" @change="setPiece('titlecard', { auto: ($event.target as HTMLInputElement).checked })" /> Title cards</label>
      </div>
      <label class="ap-check">
        <input type="checkbox" :checked="plan.scan" @change="set({ scan: ($event.target as HTMLInputElement).checked })" />
        Also when a library scan finds a new title (not only webhooks)
      </label>
    </div>

    <!-- Poster -->
    <div class="ap-piece">
      <span class="ap-title">Poster</span>
      <div class="ap-row">
        <select :value="poster.source" aria-label="Poster from" @change="onPosterSource(val($event))">
          <option value="design">Simposter design</option>
          <option value="mediux">MediUX (your ranked creators)</option>
          <option value="server">Keep the server's poster</option>
        </select>
        <select v-if="poster.source === 'design'" :value="posterValue" aria-label="Poster preset" @change="onPosterPreset(val($event))">
          <option value="">Pick a preset</option>
          <option v-for="p in posterPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
        <select v-else :value="overlaySelect" aria-label="Overlays" @change="onOverlays(val($event))">
          <option value="off">No overlays</option>
          <option v-for="p in posterPresets" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
        </select>
      </div>
      <div v-if="mediuxPoster" class="ap-row">
        <span class="ap-label">While no ranked creator has it</span>
        <select :value="waitingValue" aria-label="While no ranked creator has it" @change="onWaiting(val($event))">
          <option value="server">Keep the server's poster</option>
          <option v-for="p in posterPresets" :key="p.id" :value="p.id">Make it with {{ p.name || p.id }}</option>
        </select>
      </div>
      <div v-if="poster.source !== 'design'" class="ap-row ap-minor">
        <span class="ap-label">Design preset (titles set to Simposter design by hand or a rule)</span>
        <select :value="posterValue" aria-label="Design preset" @change="onPosterPreset(val($event))">
          <option value="">None</option>
          <option v-for="p in posterPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </div>
      <span class="ap-help">
        <template v-if="poster.source === 'design'">Simposter makes the poster with this preset.</template>
        <template v-else-if="mediuxPoster">The best-ranked MediUX creator (Settings, Sources) that has it; replaced when a better-ranked one posts.</template>
        <template v-else>The server's own poster stays{{ poster.overlays ? ', with the overlays drawn on it' : '' }}.</template>
        Season posters follow the poster.
      </span>
    </div>

    <!-- Thumb art -->
    <div class="ap-piece">
      <span class="ap-title">Thumb art <span class="ap-note">Jellyfin and Emby (Silo has no thumb art)</span></span>
      <div class="ap-row">
        <select :value="plan.thumb.source" aria-label="Thumb art from" @change="setPiece('thumb', { source: val($event) })">
          <option value="design">Simposter design</option>
          <option value="server">Keep the server's</option>
        </select>
        <select v-if="plan.thumb.source === 'design'" :value="plan.thumb.presetId || ''" aria-label="Thumb art preset" @change="setPiece('thumb', { presetId: val($event) || null })">
          <option value="">The poster preset, fitted to 16:9</option>
          <option v-for="p in thumbPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </div>
    </div>

    <!-- Backdrop -->
    <div class="ap-piece">
      <span class="ap-title">Backdrop</span>
      <div class="ap-row">
        <select :value="plan.backdrop.source" aria-label="Backdrop from" @change="setPiece('backdrop', { source: val($event) })">
          <option value="tmdb">The first textless backdrop (TMDb)</option>
          <option value="mediux">MediUX (your ranked creators)</option>
          <option value="server">Keep the server's</option>
        </select>
      </div>
      <div v-if="plan.backdrop.source === 'mediux'" class="ap-row">
        <span class="ap-label">While no ranked creator has one</span>
        <select :value="plan.backdrop.waiting === 'server' ? 'server' : 'tmdb'" aria-label="While no ranked creator has a backdrop" @change="setPiece('backdrop', { waiting: val($event) as ArtPiece['waiting'] })">
          <option value="tmdb">Send the TMDb backdrop</option>
          <option value="server">Keep the server's</option>
        </select>
      </div>
      <span v-if="plan.backdrop.source === 'mediux'" class="ap-help">The best-ranked creator's backdrop is followed, and swapped when a higher-ranked creator posts one.</span>
      <span v-if="plan.backdrop.source === 'mediux' && !plan.backdrop.auto" class="ap-help ap-warn">Tick Backdrop under Send automatically to use it.</span>
    </div>

    <!-- Title cards -->
    <div v-if="isTv" class="ap-piece">
      <span class="ap-title">Title cards</span>
      <div class="ap-row">
        <select :value="card.source" aria-label="Title cards from" :disabled="mediuxPoster" @change="onCardSource(val($event))">
          <option value="design">Simposter design</option>
          <option v-if="mediuxPoster" value="mediux">MediUX (your ranked creators)</option>
          <option value="server">Keep the server's</option>
        </select>
        <select v-if="card.source === 'design'" :value="card.presetId || ''" aria-label="Title card preset" @change="setPiece('titlecard', { presetId: val($event) || null })">
          <option value="">Pick a title card preset</option>
          <option v-for="p in cardPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </div>
      <div v-if="card.source === 'mediux'" class="ap-row">
        <span class="ap-label">While no ranked creator has one</span>
        <select :value="card.waiting === 'design' ? (card.presetId || '') : ''" aria-label="While no ranked creator has a title card" @change="onCardWaiting(val($event))">
          <option value="">Keep the server's image</option>
          <option v-for="p in cardPresets" :key="p.id" :value="p.id">Make it with {{ p.name || p.id }}</option>
        </select>
      </div>
      <span class="ap-help">
        <template v-if="mediuxPoster">With MediUX posters, title cards come from MediUX too.</template>
        <template v-else-if="card.source === 'design'">A new show gets cards for every episode; later episodes of shows Simposter carded get one too.</template>
      </span>
      <span v-if="card.source === 'design' && card.auto && !card.presetId" class="ap-help ap-warn">Pick a title card preset, or no cards are made.</span>
    </div>

    <!-- MediUX: one creator or best per piece -->
    <div v-if="mediuxPoster || plan.backdrop.source === 'mediux'" class="ap-piece">
      <label class="ap-check">
        <input type="checkbox" :checked="!!plan.oneCreator" @change="set({ oneCreator: ($event.target as HTMLInputElement).checked })" />
        Keep pieces from one creator when possible
      </label>
      <span class="ap-help">Off: each piece comes from the best-ranked creator that has it, so a title can mix creators. On: the creator with the most pieces for the title is used first, and the rest are filled by rank.</span>
    </div>

    <!-- Followed sets -->
    <div v-if="isTv" class="ap-piece">
      <label class="ap-check">
        <input type="checkbox" :checked="plan.fillFollowedGaps" @change="set({ fillFollowedGaps: ($event.target as HTMLInputElement).checked })" />
        Fill gaps in followed MediUX sets
      </label>
      <span class="ap-help">A new season or episode a followed set doesn't have yet gets the design preset's season poster and the title card preset's card, until the creator adds theirs.</span>
    </div>
  </div>
</template>

<style scoped>
.art-plan { display: flex; flex-direction: column; gap: 12px; }
.ap-block, .ap-piece { display: flex; flex-direction: column; gap: 6px; padding: 10px 12px; border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 8px; }
.ap-head, .ap-title { font-weight: 600; font-size: var(--fs-small); color: var(--text-primary); }
.ap-note { font-weight: 400; font-size: var(--fs-caption); color: var(--text-muted); margin-left: 6px; }
.ap-checks { display: flex; flex-wrap: wrap; gap: 6px 18px; }
.ap-check { display: flex; align-items: center; gap: 8px; font-size: var(--fs-small); color: var(--text-primary); cursor: pointer; }
.ap-check input { width: auto; }
.ap-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.ap-row select { flex: 1 1 200px; min-width: 0; padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-small); }
.ap-label { flex: 0 0 auto; font-size: var(--fs-caption); color: var(--text-secondary); }
.ap-minor select { font-size: var(--fs-meta); }
.ap-help { font-size: var(--fs-caption); color: var(--text-muted); line-height: 1.35; }
.ap-warn { color: #fbbf24; }
</style>
