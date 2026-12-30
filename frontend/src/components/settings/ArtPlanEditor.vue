<script setup lang="ts">
// A library's artwork plan (v1.9.93, backend/art_plan.py): what Simposter
// sends on its own for each piece, where it comes from and what it's drawn
// with. Edits a copy and emits the whole plan.
import { computed, ref, useId } from 'vue'
import type { ArtPiece, ArtPlan } from '@/stores/settings'
import { groupDesign, withCardSource, withPosterSource } from '@/services/artPlanEdit'
import { useServerKinds } from '@/composables/useServerKinds'
import { showAdvanced } from './rows'
import PlanBox, { type PlanValue } from '@/components/common/PlanBox.vue'

const { hasPlex, hasSilo } = useServerKinds()
type Ref = { id: string; name?: string }
const props = withDefaults(defineProps<{
  modelValue: ArtPlan
  isTv: boolean
  // Poster presets, ids "template:preset".
  posterPresets: Ref[]
  thumbPresets: Ref[]
  cardPresets: Ref[]
  // v1.9.161: backdrop presets, for drawing the TMDb backdrop through one.
  backdropPresets?: Ref[]
  // v2.2.0-beta.12: false when no server of this library takes thumb art.
  hasThumb?: boolean
  // v2.2.0 release 3: the first-run wizard shows only the poster's plan box.
  posterOnly?: boolean
  // Settings shows the poster and the other art apart, and sets "check on a
  // library scan" under Triggers.
  part?: 'poster' | 'other'
}>(), { hasThumb: true, backdropPresets: undefined, posterOnly: false, part: undefined })
const emit = defineEmits<{ (e: 'update:modelValue', plan: ArtPlan): void }>()

const plan = computed(() => props.modelValue)
// v2.2.0 release 3: the followed-sets fold starts open when the option is on.
const gapsOpen = ref(!!props.modelValue.fillFollowedGaps)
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
function chk(e: Event): boolean {
  return (e.target as HTMLInputElement).checked
}
function val(e: Event): string {
  return (e.target as HTMLSelectElement).value
}

const poster = computed(() => plan.value.poster)
const mediuxPoster = computed(() => poster.value.source === 'mediux')
const posterValue = computed(() => joined(poster.value.templateId, poster.value.presetId))
const posterName = computed(() => props.posterPresets.find(p => p.id === posterValue.value)?.name || poster.value.presetId || '')
const overlayValue = computed(() => joined(poster.value.overlayTemplateId, poster.value.overlayPresetId))
const waitingValue = computed(() => poster.value.waiting === 'design'
  ? joined(poster.value.waitingTemplateId || poster.value.templateId, poster.value.waitingPresetId || poster.value.presetId)
  : 'server')

// The design a title gets when you switch it to Simposter design, with none of its own set here.
const uid = useId()
const standIn = computed(() => groupDesign({ ...poster.value, presetId: null }))
const sameAs = computed(() => standIn.value.id
  ? `Same as ${standIn.value.from === 'missing' ? 'If missing' : 'Overlays'} (${props.posterPresets.find(p => p.id === standIn.value.id)?.name || standIn.value.id.split(':').pop()})` : '')
const showOwnDesign = computed(() => poster.value.source !== 'design' && !props.posterOnly
  && (showAdvanced.value || !standIn.value.id || (!!posterValue.value && posterValue.value !== standIn.value.id)))

function onPosterPreset(v: string) {
  const [t, p] = split(v)
  setPiece('poster', { templateId: t, presetId: p })
}

// v2.1.21: the poster as one plan box (From, Overlays, If missing), the same
// box rules and the editor use. If missing also sets "fill gaps in followed
// MediUX sets", so a MediUX library says it once.
const planValue = computed<PlanValue>(() => {
  const p = poster.value
  const from = p.source === 'design' ? 'design' : p.source === 'mediux' ? 'mediux' : (p.overlays ? 'server' : 'leave')
  return {
    from,
    // Overlays on with no preset of their own use the design preset ('inherit').
    overlay: p.overlays ? (overlayValue.value || 'inherit') : '',
    missing: waitingValue.value,
    design: posterValue.value,
  }
})
// The followed-set gap fill disagrees with If missing (set apart before v2.1.21).
const followGapsDiffer = computed(() => props.isTv && mediuxPoster.value
  && !!plan.value.fillFollowedGaps !== (poster.value.waiting === 'design'))
function onPlanBox(nv: PlanValue) {
  const cur = planValue.value
  let next: ArtPlan = plan.value
  if (nv.from !== cur.from) next = withPosterSource(next, nv.from === 'leave' ? 'server' : nv.from)
  const po = { ...next.poster }
  if (nv.from === 'mediux' || nv.from === 'server') {
    if (nv.overlay === 'inherit') {
      Object.assign(po, { overlays: true, overlayTemplateId: null, overlayPresetId: null })
    } else if (nv.overlay) {
      const [t, id] = split(nv.overlay)
      Object.assign(po, { overlays: true, overlayTemplateId: t, overlayPresetId: id })
    } else {
      po.overlays = false
    }
  } else if (nv.from === 'leave') {
    po.overlays = false
  }
  if (nv.design !== cur.design && nv.design) {
    const [t, id] = split(nv.design)
    Object.assign(po, { templateId: t, presetId: id })
  }
  let gaps = next.fillFollowedGaps
  if (nv.missing !== cur.missing) {
    if (nv.missing === 'server') {
      po.waiting = 'server'
      gaps = false
    } else {
      const [t, id] = split(nv.missing)
      Object.assign(po, { waiting: 'design', waitingTemplateId: t, waitingPresetId: id })
      gaps = true
    }
  }
  emit('update:modelValue', { ...next, poster: po, fillFollowedGaps: gaps })
}

// Backdrop (v1.9.163): Simposter design draws the TMDb backdrop with a backdrop
// preset; MediUX can do the same while no creator has one.
function onBackdropSource(v: string) {
  if (v === 'design') {
    setPiece('backdrop', { source: v, presetId: plan.value.backdrop.presetId || props.backdropPresets?.[0]?.id || null })
    return
  }
  setPiece('backdrop', v === 'mediux' ? { source: v } : { source: v, presetId: null })
}
const backdropWaitingValue = computed(() => {
  const b = plan.value.backdrop
  if (b.waiting === 'design' && b.presetId) return `design:${b.presetId}`
  return b.waiting === 'server' ? 'server' : 'tmdb'
})
function onBackdropWaiting(v: string) {
  if (v.startsWith('design:')) { setPiece('backdrop', { waiting: 'design', presetId: v.slice(7) }); return }
  setPiece('backdrop', { waiting: v as ArtPiece['waiting'], presetId: null })
}

// Season posters (v1.9.104): like the poster, Simposter design, or the server's.
const season = computed(() => plan.value.season || { source: 'series' })
const seasonValue = computed(() => joined(season.value.templateId, season.value.presetId))
function onSeasonSource(v: string) {
  setPiece('season', v === 'design' ? { source: v } : { source: v, templateId: null, presetId: null })
}
function onSeasonPreset(v: string) {
  const [t, p] = split(v)
  setPiece('season', { templateId: t, presetId: p })
}

const card = computed(() => plan.value.titlecard)
function onCardSource(v: string) {
  emit('update:modelValue', withCardSource(plan.value, v))
}
// v1.9.128: overlays on the server's own title cards come from a title card
// preset (its overlays, set in Presets), like posters' overlay preset.
function onCardOverlays(v: string) {
  setPiece('titlecard', { overlays: !!v, overlayPresetId: v || null })
}
// v1.9.137: overlays on the server's own thumb art come from a thumb art preset's overlays.
function onThumbOverlays(v: string) {
  setPiece('thumb', { overlays: !!v, overlayPresetId: v || null })
}
function onCardWaiting(v: string) {
  setPiece('titlecard', v ? { waiting: 'design', presetId: v } : { waiting: 'server' })
}
</script>

<template>
  <div class="art-plan">
    <div class="ap-grid">
      <!-- Poster -->
      <section v-if="part !== 'other'" class="ap-piece" :class="{ 'ap-wide': part === 'poster' }">
        <header class="ap-head">
          <span class="ap-title">Poster</span>
          <label v-if="poster.source === 'design'" class="ap-auto"
                 title="Make and send the poster as soon as Radarr or Sonarr adds a new title. Off: new titles keep the server's poster until you make one in the editor or Batch Edit.">
            <input type="checkbox" :checked="poster.auto !== false" @change="setPiece('poster', { auto: chk($event) })" /> Auto-send
          </label>
        </header>
        <PlanBox :value="planValue" :presets="posterPresets" aria-prefix="Poster" :rows="part === 'poster'"
          :inherit-overlay-label="`the design (${posterName || 'none set'})`" @change="onPlanBox" />
        <span v-if="followGapsDiffer" class="ap-help">Shows that follow one creator's MediUX set still {{ plan.fillFollowedGaps ? 'get your design for missing pieces' : 'keep the server\'s for missing pieces' }}, as set before. Changing If missing sets both.</span>
        <span v-if="mediuxPoster" class="ap-help" title="Each piece comes from your best-ranked creator who has it. If missing is what a title gets until then, and for the pieces a followed set doesn't have. To keep one creator's set for a title, import it on the title's page or with Batch Edit.">Your best-ranked creator who has the piece, replaced when a better one posts it.</span>
        <!-- Titles you or a rule switch to Simposter design: normally the design
             named above, so it's only asked when there is none, or it differs. -->
        <div v-if="showOwnDesign" class="ap-own" data-setting="Design for titles switched to Simposter design">
          <label :for="`${uid}-own`">Titles you switch to Simposter design use</label>
          <select :id="`${uid}-own`" :value="posterValue" @change="onPosterPreset(val($event))">
            <option value="">{{ sameAs || 'Pick a design' }}</option>
            <option v-for="p in posterPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          </select>
          <span class="ap-help">One title at a time, on its page or with a tag rule. Everything else follows From.</span>
        </div>
      </section>

      <!-- Season posters (TV) -->
      <section v-if="isTv && !posterOnly && part !== 'poster'" class="ap-piece">
        <header class="ap-head">
          <span class="ap-title">Season posters</span>
        </header>
        <div class="ap-fields">
          <span class="ap-label">From</span>
          <select :value="season.source || 'series'" aria-label="Season posters from" @change="onSeasonSource(val($event))">
            <option value="series">Same as the poster</option>
            <option value="design">Simposter design</option>
            <option value="server">Keep the server's</option>
          </select>
          <div class="ap-sub">
            <template v-if="season.source === 'design'">
              <span class="ap-label">Design</span>
              <select :value="seasonValue" aria-label="Season poster design" @change="onSeasonPreset(val($event))">
                <option value="">The design{{ posterName ? ` (${posterName})` : '' }}</option>
                <option v-for="p in posterPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </template>
          </div>
        </div>
        <span v-if="season.source === 'design'" class="ap-help">Uses the design's season settings, and new shows get them along with the poster.</span>
        <span v-else-if="season.source === 'server'" class="ap-help">Automatic sends leave season posters alone. Batch Edit still sends them when you ask.</span>
      </section>

      <!-- Backdrop -->
      <section v-if="!posterOnly && part !== 'poster'" class="ap-piece">
        <header class="ap-head">
          <span class="ap-title" title="The wide background behind a title. Every server uses it: Plex, Jellyfin, Emby and Silo.">Backdrop <span class="ap-note">All servers</span></span>
          <label v-if="!(plan.backdrop.source === 'server')" class="ap-auto" title="Send it automatically when Radarr or Sonarr adds a new title">
            <input type="checkbox" :checked="!!plan.backdrop.auto" @change="setPiece('backdrop', { auto: chk($event) })" /> Auto-send
          </label>
        </header>
        <div class="ap-fields">
          <span class="ap-label">From</span>
          <!-- v1.9.163: like Thumb art, "Simposter design" then a Preset row. -->
          <select :value="plan.backdrop.source" aria-label="Backdrop from" @change="onBackdropSource(val($event))">
            <option value="design" :disabled="!(backdropPresets || []).length">Simposter design</option>
            <option value="tmdb">TMDb (first textless)</option>
            <option value="mediux">MediUX</option>
            <option value="server">Keep the server's</option>
          </select>
          <div class="ap-sub">
            <template v-if="plan.backdrop.source === 'design'">
              <span class="ap-label">Design</span>
              <select :value="plan.backdrop.presetId || ''" aria-label="Backdrop design" @change="setPiece('backdrop', { presetId: val($event) || null })">
                <option v-for="p in backdropPresets || []" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </template>
            <template v-if="plan.backdrop.source === 'mediux'">
              <span class="ap-label" title="What a title gets while none of your ranked MediUX creators has a backdrop for it">If missing</span>
              <select :value="backdropWaitingValue" aria-label="While MediUX has no backdrop" @change="onBackdropWaiting(val($event))">
                <option v-for="p in backdropPresets || []" :key="p.id" :value="`design:${p.id}`">Make it with {{ p.name || p.id }}</option>
                <option value="tmdb">Send the TMDb one</option>
                <option value="server">Keep the server's</option>
              </select>
            </template>
          </div>
        </div>
        <span v-if="plan.backdrop.source === 'mediux' && !plan.backdrop.auto" class="ap-help ap-warn">Turn on Auto-send to use it.</span>
        <span v-else-if="plan.backdrop.source !== 'server' && !(backdropPresets || []).length" class="ap-help">Make a backdrop design in Designs to use Simposter design.</span>
      </section>

      <!-- Thumb art -->
      <section v-if="hasThumb && !posterOnly && part !== 'poster'" class="ap-piece">
        <header class="ap-head">
          <span class="ap-title" :title="'The wide tile Jellyfin and Emby show in rows.' + (hasPlex ? ' Plex has none.' : '') + (hasSilo ? ' Silo shows its backdrop, or this thumb art when it takes thumb art as its backdrop (Settings → Connections).' : '')">Thumb art <span class="ap-note">Jellyfin, Emby</span></span>
          <label v-if="!(plan.thumb.source === 'server')" class="ap-auto" title="Send it automatically when Radarr or Sonarr adds a new title">
            <input type="checkbox" :checked="!!plan.thumb.auto" @change="setPiece('thumb', { auto: chk($event) })" /> Auto-send
          </label>
        </header>
        <div class="ap-fields">
          <span class="ap-label">From</span>
          <select :value="plan.thumb.source" aria-label="Thumb art from" @change="setPiece('thumb', { source: val($event) })">
            <option value="design">Simposter design</option>
            <option value="server">Keep the server's</option>
          </select>
          <div class="ap-sub">
            <template v-if="plan.thumb.source === 'design'">
              <span class="ap-label">Design</span>
              <select :value="plan.thumb.presetId || ''" aria-label="Thumb art design" @change="setPiece('thumb', { presetId: val($event) || null })">
                <option value="">Poster design at 16:9</option>
                <option v-for="p in thumbPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </template>
            <template v-if="plan.thumb.source === 'server'">
              <span class="ap-label">Overlays</span>
              <select :value="plan.thumb.overlays ? (plan.thumb.overlayPresetId || '') : ''" aria-label="Thumb art overlays from" @change="onThumbOverlays(val($event))">
                <option value="">None</option>
                <option v-for="p in thumbPresets" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
              </select>
            </template>
          </div>
        </div>
        <span v-if="plan.thumb.source === 'server' && plan.thumb.overlays" class="ap-help" title="Pick them in Designs, under the thumb art design. Overlay check keeps them up to date and adds them to new titles.">Drawn on each title's own thumb art, on Jellyfin and Emby.</span>
      </section>

      <!-- Title cards -->
      <section v-if="isTv && !posterOnly && part !== 'poster'" class="ap-piece">
        <header class="ap-head">
          <span class="ap-title">Title cards</span>
          <label v-if="!(card.source === 'server' || mediuxPoster)" class="ap-auto" title="Send them automatically when Sonarr adds a new show or episode">
            <input type="checkbox" :checked="!!card.auto" @change="setPiece('titlecard', { auto: chk($event) })" /> Auto-send
          </label>
        </header>
        <div class="ap-fields">
          <span class="ap-label">From</span>
          <select :value="card.source" aria-label="Title cards from" :disabled="mediuxPoster" :title="mediuxPoster ? 'With MediUX posters, title cards come from MediUX too' : ''" @change="onCardSource(val($event))">
            <option value="design">Simposter design</option>
            <option value="mediux">MediUX</option>
            <option value="server">Keep the server's</option>
          </select>
          <div class="ap-sub">
            <template v-if="card.source === 'design'">
              <span class="ap-label">Design</span>
              <select :value="card.presetId || ''" aria-label="Title card design" @change="setPiece('titlecard', { presetId: val($event) || null })">
                <option value="">Pick a design</option>
                <option v-for="p in cardPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
              </select>
            </template>
            <template v-if="card.source === 'server'">
              <span class="ap-label">Overlays</span>
              <select :value="card.overlays ? (card.overlayPresetId || '') : ''" aria-label="Title card overlays from" @change="onCardOverlays(val($event))">
                <option value="">None</option>
                <option v-for="p in cardPresets" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
              </select>
            </template>
            <template v-if="card.source === 'mediux'">
              <span class="ap-label">Overlays</span>
              <select :value="card.mediuxOverlayPresetId || ''" aria-label="Overlays on MediUX title cards" @change="setPiece('titlecard', { mediuxOverlayPresetId: val($event) || null })">
                <option value="">None</option>
                <option v-for="p in cardPresets" :key="p.id" :value="p.id">Overlays from {{ p.name || p.id }}</option>
              </select>
              <span class="ap-label" title="What an episode gets while none of your ranked MediUX creators has a title card for it">If missing</span>
              <select :value="card.waiting === 'design' ? (card.presetId || '') : ''" aria-label="While MediUX has no title card" @change="onCardWaiting(val($event))">
                <option value="">Keep the server's</option>
                <option v-for="p in cardPresets" :key="p.id" :value="p.id">Make it with {{ p.name || p.id }}</option>
              </select>
            </template>
          </div>
        </div>
        <span v-if="card.source === 'design' && card.auto && !card.presetId" class="ap-help ap-warn">Pick a design, or no cards are made.</span>
        <span v-if="card.source === 'mediux' && !mediuxPoster && !card.auto" class="ap-help ap-warn">Turn on Auto-send to use it.</span>
        <span v-if="card.source === 'mediux' && !mediuxPoster && card.auto" class="ap-help">Each episode gets the best-ranked creator's title card, checked daily, for shows whose poster plan is Simposter design.</span>
        <span v-if="card.source === 'mediux' && card.mediuxOverlayPresetId" class="ap-help">Drawn on each MediUX title card sent. Overlay check keeps them up to date.</span>
        <span v-if="card.source === 'server' && card.overlays" class="ap-help" title="Pick them in Designs, under the title card design. Overlay check keeps them up to date, and new episodes get them a few minutes after Sonarr or Tautulli reports them.">Drawn on each episode's own image.</span>
      </section>
    </div>

    <!-- Options -->
    <div v-if="!posterOnly && part !== 'poster'" class="ap-options">
      <label v-if="!part" class="ap-check" title="Radarr's and Sonarr's webhook tells Simposter about a new title straight away. Tick this for a library they don't manage, or as a backup if a webhook is missed.">
        <input type="checkbox" :checked="plan.scan" @change="set({ scan: chk($event) })" />
        Also check for new titles when a library scan runs
      </label>
      <label v-if="mediuxPoster || plan.backdrop.source === 'mediux' || card.source === 'mediux'" class="ap-check"
             title="Off: each piece comes from the best-ranked creator that has it. On: the creator with the most pieces for the title is used first, and the rest are filled by rank.">
        <input type="checkbox" :checked="!!plan.oneCreator" @change="set({ oneCreator: chk($event) })" />
        MediUX: keep pieces from one creator when possible
      </label>
      <!-- v2.2.0 release 3: with MediUX as From, If missing sets this; otherwise it folds under Advanced. -->
      <details v-if="isTv && !mediuxPoster" class="ap-adv" :open="gapsOpen" @toggle="gapsOpen = ($event.target as HTMLDetailsElement).open">
        <summary>Advanced: shows that follow a MediUX set</summary>
        <label class="ap-check">
          <input type="checkbox" :checked="plan.fillFollowedGaps" @change="set({ fillFollowedGaps: chk($event) })" />
          <span>
            Make missing pieces with Simposter design
            <span class="ap-help ap-block">A new season or episode the followed set doesn't have yet is made with the design and title card design until the creator adds theirs. Shows you imported with Batch Edit and a "Fill with" choice use that choice instead. With MediUX as the poster's From, the If missing row sets this.</span>
          </span>
        </label>
      </details>
    </div>
  </div>
</template>

<style scoped>
.ap-piece.ap-wide { grid-column: 1 / -1; max-width: none; width: 100%; }
.ap-adv > summary { cursor: pointer; font-size: var(--fs-small); color: var(--text-secondary); padding: 2px 0; }
.ap-adv > summary:hover { color: var(--text-primary); }
.ap-adv[open] > summary { margin-bottom: 6px; }
.ap-own { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; max-width: 420px; }
.ap-own label { font-size: var(--fs-small); color: var(--text-secondary); }
.art-plan { display: flex; flex-direction: column; gap: 12px; }
.ap-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(320px, 100%), 1fr)); gap: 10px; }
.ap-piece { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border: 1px solid rgba(255, 255, 255, 0.06); border-radius: 8px; background: rgba(255, 255, 255, 0.015); }
.ap-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.ap-title { font-weight: 600; font-size: var(--fs-small); color: var(--text-primary); }
.ap-note { font-weight: 400; font-size: var(--fs-caption); color: var(--text-muted); margin-left: 4px; }
.ap-auto { display: flex; align-items: center; gap: 6px; font-size: var(--fs-caption); color: var(--text-secondary); cursor: pointer; white-space: nowrap; }
.ap-auto.off { opacity: 0.5; cursor: default; }
.ap-auto input, .ap-check input { width: auto; margin: 0; }
.ap-check input { margin-top: 3px; }
.ap-fields { display: grid; grid-template-columns: 96px minmax(0, 1fr); align-items: center; gap: 6px 10px; }
/* v2.1.18: rows that depend on the From row, indented under it with a guide line. */
.ap-sub { grid-column: 1 / -1; display: grid; grid-template-columns: max-content minmax(0, 1fr); align-items: center; gap: 6px 10px; margin-left: 10px; padding-left: 10px; border-left: 2px solid color-mix(in srgb, var(--text-secondary) 28%, transparent); }
.ap-sub:empty { display: none; }
.ap-sub .ap-label { min-width: 74px; }
/* The library's design preset, set apart under its own heading. */
.ap-group { display: flex; flex-direction: column; gap: 6px; margin-top: 2px; padding-top: 8px; border-top: 1px dashed rgba(255, 255, 255, 0.1); }
.ap-group-title { font-size: var(--fs-caption); font-weight: 600; color: var(--text-secondary); }
.ap-label { font-size: var(--fs-caption); color: var(--text-secondary); white-space: nowrap; }
.ap-label[title], .ap-title[title], .ap-check[title] { cursor: help; }
.ap-fields select { width: 100%; min-width: 0; padding: 5px 8px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-small); }
.ap-help { font-size: var(--fs-caption); color: var(--text-muted); line-height: 1.35; }
.ap-block { display: block; margin-top: 2px; }
.ap-warn { color: #fbbf24; }
.ap-options { display: flex; flex-direction: column; gap: 6px; padding: 2px 2px 0; }
.ap-check { display: flex; align-items: flex-start; gap: 8px; font-size: var(--fs-small); color: var(--text-primary); }
/* Phones: a little less padding, and the label column narrower. */
@media (max-width: 600px) {
  .ap-piece { padding: 8px 10px; }
  .ap-fields, .ap-sub { grid-template-columns: minmax(0, 1fr); gap: 3px; }
  .ap-fields .ap-label:not(:first-child) { margin-top: 6px; }
  .ap-sub { margin-top: 4px; }
}
</style>
