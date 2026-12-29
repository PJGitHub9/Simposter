<script setup lang="ts">
// pr-116 edits: a walkthrough of one library's Artwork, one question at a
// time, like the poster setup guide. It edits a copy of the plan; "Use these
// choices" puts it in the library window, and Save Changes keeps it.
import { computed, ref } from 'vue'
import GuideShell from '@/components/common/GuideShell.vue'
import { useSettingsStore, type ArtPlan } from '@/stores/settings'
import { joinPreset, splitPreset, withCardSource, withPiece, withPosterSource } from '@/services/artPlanEdit'
import { useServerKinds } from '@/composables/useServerKinds'

const { hasPlex, thumbElsewhere } = useServerKinds()
type Ref = { id: string; name?: string }
const props = withDefaults(defineProps<{
  modelValue: ArtPlan
  isTv: boolean
  libraryName: string
  posterPresets: Ref[]
  thumbPresets: Ref[]
  cardPresets: Ref[]
  backdropPresets?: Ref[]  // v1.9.163
  ruleCount: number
  hasThumb?: boolean  // v2.2.0-beta.12: false when no server here takes it
}>(), { hasThumb: true, backdropPresets: undefined })
const emit = defineEmits<{ (e: 'close'): void; (e: 'apply', plan: ArtPlan): void }>()

const settings = useSettingsStore()
const ranking = computed(() => settings.mediux.value?.creatorRanking || [])
const mediuxOn = computed(() => !!settings.mediux.value?.enabled)

const plan = ref<ArtPlan>(JSON.parse(JSON.stringify(props.modelValue)))
const p = computed(() => plan.value)
const kind = computed(() => (props.isTv ? 'shows' : 'movies'))
const one = computed(() => (props.isTv ? 'show' : 'movie'))
const arr = computed(() => (props.isTv ? 'Sonarr' : 'Radarr'))
const nameOf = (list: Ref[], id?: string | null) => (id ? list.find(x => x.id === id)?.name || id : '')
const posterPreset = computed(() => joinPreset(p.value.poster.templateId, p.value.poster.presetId))
const anyMediux = computed(() => p.value.poster.source === 'mediux' || p.value.backdrop.source === 'mediux'
  || (props.isTv && p.value.titlecard.source === 'mediux'))

function setPoster(v: string) { plan.value = withPosterSource(plan.value, v) }
function setCards(v: string) { plan.value = withCardSource(plan.value, v) }
function setPosterPreset(v: string) {
  const [t, id] = splitPreset(v)
  plan.value = withPiece(plan.value, 'poster', { templateId: t, presetId: id })
}
const waitingValue = computed(() => p.value.poster.waiting === 'design'
  ? joinPreset(p.value.poster.waitingTemplateId || p.value.poster.templateId, p.value.poster.waitingPresetId || p.value.poster.presetId)
  : 'server')
function setWaiting(v: string) {
  if (v === 'server') { plan.value = withPiece(plan.value, 'poster', { waiting: 'server' }); return }
  const [t, id] = splitPreset(v)
  plan.value = withPiece(plan.value, 'poster', { waiting: 'design', waitingTemplateId: t, waitingPresetId: id })
}
const overlayValue = computed(() => !p.value.poster.overlays ? ''
  : joinPreset(p.value.poster.overlayTemplateId, p.value.poster.overlayPresetId) || posterPreset.value)
function setOverlays(v: string) {
  if (!v) { plan.value = withPiece(plan.value, 'poster', { overlays: false }); return }
  const [t, id] = splitPreset(v)
  plan.value = withPiece(plan.value, 'poster', { overlays: true, overlayTemplateId: t, overlayPresetId: id })
}
const seasonValue = computed(() => joinPreset(p.value.season?.templateId, p.value.season?.presetId))
function setSeason(v: string) {
  plan.value = withPiece(plan.value, 'season', v === 'design' ? { source: v } : { source: v, templateId: null, presetId: null })
}
function setSeasonPreset(v: string) {
  const [t, id] = splitPreset(v)
  plan.value = withPiece(plan.value, 'season', { templateId: t, presetId: id })
}
const cardWaiting = computed(() => (p.value.titlecard.waiting === 'design' ? p.value.titlecard.presetId || '' : ''))
function setCardWaiting(v: string) {
  plan.value = withPiece(plan.value, 'titlecard', v ? { waiting: 'design', presetId: v } : { waiting: 'server' })
}
function setCardOverlays(v: string) {
  plan.value = withPiece(plan.value, 'titlecard', { overlays: !!v, overlayPresetId: v || null })
}
function val(e: Event): string { return (e.target as HTMLSelectElement).value }
function chk(e: Event): boolean { return (e.target as HTMLInputElement).checked }

type Step = 'intro' | 'poster' | 'posterMore' | 'season' | 'cards' | 'extras' | 'when' | 'followed' | 'rules' | 'summary'
const steps = computed<Step[]>(() => {
  const s: Step[] = ['intro', 'poster']
  if (p.value.poster.source !== 'design') s.push('posterMore')
  if (props.isTv) s.push('season', 'cards')
  s.push('extras', 'when')
  if (props.isTv || anyMediux.value) s.push('followed')
  s.push('rules', 'summary')
  return s
})
const step = ref<Step>('intro')
const idx = computed(() => Math.max(0, steps.value.indexOf(step.value)))
const next = () => { step.value = steps.value[Math.min(idx.value + 1, steps.value.length - 1)]! }
const back = () => { step.value = steps.value[Math.max(idx.value - 1, 0)]! }
const canNext = computed(() => step.value !== 'poster' || p.value.poster.source !== 'design' || !!posterPreset.value)

// What the library does, in words (the last screen).
const lines = computed<string[]>(() => {
  const out: string[] = []
  const po = p.value.poster
  const k = kind.value
  const design = nameOf(props.posterPresets, posterPreset.value)
  if (po.source === 'design') {
    out.push(`Posters: made with ${design || 'your preset'}${po.auto !== false ? `, made automatically for new ${k}` : ', only when you make them'}.`)
  } else if (po.source === 'mediux') {
    const until = waitingValue.value === 'server' ? 'the poster on the server stays'
      : `${nameOf(props.posterPresets, waitingValue.value)} makes one`
    const ov = po.overlays ? `, with ${nameOf(props.posterPresets, overlayValue.value)}'s overlays` : ''
    out.push(`Posters: MediUX (auto pick), from your best-ranked creator that has one${ov}. Until one of them does, ${until}. A better-ranked creator's poster replaces it later.`)
  } else {
    out.push(`Posters: the server keeps its own${po.overlays ? `, with ${nameOf(props.posterPresets, overlayValue.value)}'s overlays drawn on it` : ', untouched'}.`)
  }
  out.push(`The poster plan applies to every ${k.slice(0, -1)} without a rule or its own plan, the ones you have now too, once you save.`)
  if (props.isTv) {
    const se = p.value.season?.source || 'series'
    out.push(se === 'series' ? 'Season posters: same as the poster.'
      : se === 'design' ? `Season posters: made with ${nameOf(props.posterPresets, seasonValue.value) || design || 'the design preset'}.`
        : 'Season posters: the server keeps its own.')
    const tc = p.value.titlecard
    const ccOv = tc.source === 'mediux' && tc.mediuxOverlayPresetId ? `, with ${nameOf(props.cardPresets, tc.mediuxOverlayPresetId)}'s overlays` : ''
    out.push(tc.source === 'mediux'
      ? `Title cards: MediUX (auto pick)${ccOv}. Until a creator has one, ${cardWaiting.value ? `${nameOf(props.cardPresets, cardWaiting.value)} makes it` : 'the server keeps its own'}.`
      : tc.source === 'design'
        ? `Title cards: made with ${nameOf(props.cardPresets, tc.presetId) || 'a title card preset (pick one)'}${tc.auto ? ' for new episodes' : ', only when you make them'}.`
        : `Title cards: the server keeps its own${tc.overlays ? `, with ${nameOf(props.cardPresets, tc.overlayPresetId)}'s overlays` : ''}.`)
  }
  const bd = p.value.backdrop
  out.push(bd.source === 'server' || !bd.auto ? 'Backdrop: left as the server has it.'
    : bd.source === 'mediux' ? `Backdrop: MediUX (auto pick), else ${bd.waiting === 'server' ? 'the server keeps its own'
      : bd.waiting === 'design' && bd.presetId ? `made with ${nameOf(props.backdropPresets || [], bd.presetId)}` : 'TMDb\'s textless one'}.`
      : bd.source === 'design' ? `Backdrop: made with ${nameOf(props.backdropPresets || [], bd.presetId) || 'a backdrop preset (pick one)'}.`
      : 'Backdrop: TMDb\'s first textless one.')
  const th = p.value.thumb
  if (props.hasThumb) out.push(th.source === 'server' || !th.auto ? `Thumb art: the server keeps its own${th.source === 'server' && th.overlays ? `, with ${nameOf(props.thumbPresets, th.overlayPresetId)}'s overlays (Jellyfin, Emby)` : ''}.`
    : `Thumb art (Jellyfin, Emby): made with ${nameOf(props.thumbPresets, th.presetId) || 'the poster preset at 16:9'}.`)
  out.push(p.value.scan ? `New ${k} get their artwork as soon as ${arr.value} adds them, and when a library scan finds them.`
    : `New ${k} get their artwork as soon as ${arr.value} adds them (library scans don't look for new ${k}).`)
  if (props.isTv) out.push(p.value.fillFollowedGaps ? 'Shows that follow a MediUX set: a new season or episode the set lacks gets your presets until the creator adds theirs.'
    : 'Shows that follow a MediUX set: a new season or episode the set lacks keeps the server\'s until the creator adds theirs.')
  return out
})
</script>

<template>
  <GuideShell :title="`Walk through ${libraryName || 'this library'}`" :index="idx" :count="steps.length" :can-next="canNext"
              finish-label="Use these choices" @close="emit('close')" @back="back" @next="next" @finish="emit('apply', plan)">
    <template v-if="step === 'intro'">
      <h3>What should {{ libraryName || 'this library' }} get on its own?</h3>
      <p>A few questions about this library's artwork: the poster, {{ isTv ? 'season posters, title cards, ' : '' }}{{ hasThumb ? 'the backdrop and thumb art' : 'and the backdrop' }}. Each answer fills in the Artwork box, so you can check it before you save.</p>
      <p class="g-note">Nothing changes until you press Save Changes. A label or tag rule, or a plan set by hand in a title's window, still wins over this.</p>
    </template>

    <template v-else-if="step === 'poster'">
      <h3>Where should posters come from?</h3>
      <label class="g-opt"><input type="radio" :checked="p.poster.source === 'design'" @change="setPoster('design')" />
        <span>Simposter design<span class="g-sub">Simposter makes each poster with one of your presets.</span></span></label>
      <div v-if="p.poster.source === 'design'" class="g-row">
        <span>Preset</span>
        <select :value="posterPreset" aria-label="Poster preset" @change="setPosterPreset(val($event))">
          <option value="">Pick a preset</option>
          <option v-for="x in posterPresets" :key="x.id" :value="x.id">{{ x.name || x.id }}</option>
        </select>
      </div>
      <label class="g-opt"><input type="radio" :checked="p.poster.source === 'mediux'" @change="setPoster('mediux')" />
        <span>MediUX (auto pick)<span class="g-sub">Each poster{{ isTv ? ', season poster and title card' : '' }} comes from your best-ranked MediUX creator that has it, and moves up when a better one posts it.</span></span></label>
      <p v-if="p.poster.source === 'mediux' && !mediuxOn" class="g-warn">MediUX is off (Settings → Sources), so every title gets the "If missing" choice on the next screen.</p>
      <p v-else-if="p.poster.source === 'mediux' && !ranking.length" class="g-note">No creators are ranked yet (Settings → Sources), so each title takes its most popular MediUX set.</p>
      <label class="g-opt"><input type="radio" :checked="p.poster.source === 'server'" @change="setPoster('server')" />
        <span>Keep the server's<span class="g-sub">The poster you or another app put there stays. Simposter can still draw overlays on it.</span></span></label>
      <p class="g-note">Want one creator's whole set for a title instead? Import it in the title's window or with Batch Edit: that title then follows the set, whatever you pick here.</p>
    </template>

    <template v-else-if="step === 'posterMore'">
      <template v-if="p.poster.source === 'mediux'">
        <h3>While none of your creators has a poster</h3>
        <p>Some titles have no set from your ranked creators yet. Until one posts a poster:</p>
        <div class="g-row">
          <span>If missing</span>
          <select :value="waitingValue" aria-label="If missing" @change="setWaiting(val($event))">
            <option value="server">Keep the server's</option>
            <option v-for="x in posterPresets" :key="x.id" :value="x.id">Make it with {{ x.name || x.id }}</option>
          </select>
        </div>
        <p class="g-note">The creator's poster replaces it once they add one.</p>
      </template>
      <h3>{{ p.poster.source === 'mediux' ? 'Overlays on the MediUX posters?' : 'Overlays on the server\'s posters?' }}</h3>
      <p>Draw a preset's overlays (ratings, resolution and so on) on {{ p.poster.source === 'mediux' ? 'the creator\'s poster' : 'the poster the server has' }}.</p>
      <div class="g-row">
        <span>Overlays</span>
        <select :value="overlayValue" aria-label="Overlays" @change="setOverlays(val($event))">
          <option value="">None</option>
          <option v-for="x in posterPresets" :key="x.id" :value="x.id">From {{ x.name || x.id }}</option>
        </select>
      </div>
    </template>

    <template v-else-if="step === 'season'">
      <h3>Season posters</h3>
      <label class="g-opt"><input type="radio" :checked="(p.season?.source || 'series') === 'series'" @change="setSeason('series')" />
        <span>Same as the poster<span class="g-sub">{{ p.poster.source === 'mediux' ? 'From your MediUX creators, like the poster.' : p.poster.source === 'design' ? 'Made with the poster preset\'s season settings.' : 'Left as the server has them.' }}</span></span></label>
      <label class="g-opt"><input type="radio" :checked="p.season?.source === 'design'" @change="setSeason('design')" />
        <span>Simposter design<span class="g-sub">Made with a preset, whatever the poster comes from.</span></span></label>
      <div v-if="p.season?.source === 'design'" class="g-row">
        <span>Preset</span>
        <select :value="seasonValue" aria-label="Season poster preset" @change="setSeasonPreset(val($event))">
          <option value="">The design preset</option>
          <option v-for="x in posterPresets" :key="x.id" :value="x.id">{{ x.name || x.id }}</option>
        </select>
      </div>
      <label class="g-opt"><input type="radio" :checked="p.season?.source === 'server'" @change="setSeason('server')" />
        <span>Keep the server's<span class="g-sub">Automatic sends leave them alone. Batch Edit still sends them when you ask.</span></span></label>
    </template>

    <template v-else-if="step === 'cards'">
      <h3>Title cards (each episode's picture)</h3>
      <template v-if="p.poster.source === 'mediux'">
        <p>With MediUX (auto pick) posters, title cards come from your MediUX creators too.</p>
      </template>
      <template v-else>
        <label class="g-opt"><input type="radio" :checked="p.titlecard.source === 'design'" @change="setCards('design')" />
          <span>Simposter design<span class="g-sub">Made with a title card preset.</span></span></label>
        <div v-if="p.titlecard.source === 'design'" class="g-row">
          <span>Preset</span>
          <select :value="p.titlecard.presetId || ''" aria-label="Title card preset" @change="plan = withPiece(plan, 'titlecard', { presetId: val($event) || null })">
            <option value="">Pick a preset</option>
            <option v-for="x in cardPresets" :key="x.id" :value="x.id">{{ x.name || x.id }}</option>
          </select>
        </div>
        <label v-if="p.titlecard.source === 'design'" class="g-opt g-row">
          <input type="checkbox" :checked="!!p.titlecard.auto" @change="plan = withPiece(plan, 'titlecard', { auto: chk($event) })" />
          <span>Make them automatically for new shows and episodes</span></label>
        <label class="g-opt"><input type="radio" :checked="p.titlecard.source === 'mediux'" @change="setCards('mediux')" />
          <span>MediUX (auto pick)<span class="g-sub">Each episode gets your best-ranked creator's card, checked daily.</span></span></label>
        <label class="g-opt"><input type="radio" :checked="p.titlecard.source === 'server'" @change="setCards('server')" />
          <span>Keep the server's<span class="g-sub">Each episode keeps its own picture. Simposter can draw a title card preset's overlays on it.</span></span></label>
        <div v-if="p.titlecard.source === 'server'" class="g-row">
          <span>Overlays</span>
          <select :value="p.titlecard.overlays ? (p.titlecard.overlayPresetId || '') : ''" aria-label="Title card overlays" @change="setCardOverlays(val($event))">
            <option value="">None</option>
            <option v-for="x in cardPresets" :key="x.id" :value="x.id">From {{ x.name || x.id }}</option>
          </select>
        </div>
      </template>
      <template v-if="p.titlecard.source === 'mediux'">
        <div class="g-row">
          <span>If missing</span>
          <select :value="cardWaiting" aria-label="While no creator has a title card" @change="setCardWaiting(val($event))">
            <option value="">Keep the server's</option>
            <option v-for="x in cardPresets" :key="x.id" :value="x.id">Make it with {{ x.name || x.id }}</option>
          </select>
        </div>
        <div class="g-row">
          <span>Overlays</span>
          <select :value="p.titlecard.mediuxOverlayPresetId || ''" aria-label="Overlays on MediUX title cards" @change="plan = withPiece(plan, 'titlecard', { mediuxOverlayPresetId: val($event) || null })">
            <option value="">None</option>
            <option v-for="x in cardPresets" :key="x.id" :value="x.id">From {{ x.name || x.id }}</option>
          </select>
        </div>
        <p class="g-note">A card made with a preset is a placeholder: the creator's card replaces it once they add one.</p>
      </template>
    </template>

    <template v-else-if="step === 'extras'">
      <h3>{{ hasThumb ? 'Backdrop and thumb art' : 'Backdrop' }}</h3>
      <p class="g-note">Backdrop: the wide background, on every server.<template v-if="hasThumb"> Thumb art: the wide tile Jellyfin and Emby show in rows.{{ thumbElsewhere }}</template></p>
      <div class="g-block">
        <strong>Backdrop</strong>
        <label class="g-opt"><input type="checkbox" :checked="!!p.backdrop.auto && p.backdrop.source !== 'server'" @change="plan = withPiece(plan, 'backdrop', chk($event) ? { auto: true, source: p.backdrop.source === 'server' ? 'tmdb' : p.backdrop.source } : { auto: false })" />
          <span>Send a backdrop for new {{ kind }}</span></label>
        <div v-if="p.backdrop.auto && p.backdrop.source !== 'server'" class="g-row">
          <span>From</span>
          <select :value="p.backdrop.source" aria-label="Backdrop from" @change="plan = withPiece(plan, 'backdrop', val($event) === 'design'
            ? { source: 'design', presetId: p.backdrop.presetId || backdropPresets?.[0]?.id || null }
            : { source: val($event), presetId: null })">
            <option value="design" :disabled="!(backdropPresets || []).length">Simposter design</option>
            <option value="tmdb">TMDb (first textless)</option>
            <option value="mediux">MediUX (auto pick)</option>
          </select>
        </div>
        <div v-if="p.backdrop.auto && p.backdrop.source === 'design'" class="g-row">
          <span>Preset</span>
          <select :value="p.backdrop.presetId || ''" aria-label="Backdrop preset" @change="plan = withPiece(plan, 'backdrop', { presetId: val($event) || null })">
            <option v-for="x in backdropPresets || []" :key="x.id" :value="x.id">{{ x.name || x.id }}</option>
          </select>
        </div>
        <div v-if="p.backdrop.auto && p.backdrop.source === 'mediux'" class="g-row">
          <span>If missing</span>
          <select :value="p.backdrop.waiting === 'server' ? 'server' : 'tmdb'" aria-label="While no creator has a backdrop" @change="plan = withPiece(plan, 'backdrop', { waiting: val($event) as 'server' | 'tmdb', presetId: null })">
            <option value="tmdb">Send the TMDb one</option>
            <option value="server">Keep the server's</option>
          </select>
        </div>
      </div>
      <div v-if="hasThumb" class="g-block">
        <strong>Thumb art <span class="g-sub">Jellyfin and Emby</span></strong>
        <label class="g-opt"><input type="checkbox" :checked="!!p.thumb.auto && p.thumb.source !== 'server'" @change="plan = withPiece(plan, 'thumb', chk($event) ? { auto: true, source: 'design' } : { auto: false })" />
          <span>Make thumb art for new {{ kind }}</span></label>
        <div v-if="p.thumb.auto && p.thumb.source !== 'server'" class="g-row">
          <span>Preset</span>
          <select :value="p.thumb.presetId || ''" aria-label="Thumb art preset" @change="plan = withPiece(plan, 'thumb', { presetId: val($event) || null })">
            <option value="">Poster preset at 16:9</option>
            <option v-for="x in thumbPresets" :key="x.id" :value="x.id">{{ x.name || x.id }}</option>
          </select>
        </div>
      </div>
    </template>

    <template v-else-if="step === 'when'">
      <h3>What happens when a new {{ one }} is added?</h3>
      <p>When {{ arr }} adds a {{ one }}, its webhook tells Simposter straight away, and Simposter sends the artwork you picked on the earlier steps: the poster, and any other pieces set to go out automatically.</p>
      <label v-if="p.poster.source === 'design'" class="g-opt"><input type="checkbox" :checked="p.poster.auto !== false" @change="plan = withPiece(plan, 'poster', { auto: chk($event) })" />
        <span>Make the poster for each new {{ one }} automatically<span class="g-sub">Made with {{ nameOf(posterPresets, posterPreset) || 'your preset' }}{{ isTv ? ', season posters included' : '' }}. Off: new {{ kind }} keep the server's poster until you make one in the editor or Batch Edit. {{ hasThumb ? (isTv ? 'Backdrops, thumb art and title cards' : 'Backdrops and thumb art') : isTv ? 'Backdrops and title cards' : 'Backdrops' }} have their own switches on the earlier steps.</span></span></label>
      <p v-else class="g-note">{{ p.poster.source === 'mediux' ? `New ${kind} get a MediUX poster automatically, from your best-ranked creator that has one.` : p.poster.overlays ? `New ${kind} keep the server's poster, and your overlays are drawn on it automatically.` : `New ${kind} keep the server's poster.` }}</p>
      <label class="g-opt"><input type="checkbox" :checked="p.scan" @change="plan = { ...plan, scan: chk($event) }" />
        <span>Also check for new {{ kind }} when a library scan runs<span class="g-sub">For a library {{ arr }} doesn't manage, or as a backup if a webhook is missed. A new {{ one }} found by a scan gets the same artwork.</span></span></label>
    </template>

    <template v-else-if="step === 'followed'">
      <h3>Titles that follow one creator's MediUX set</h3>
      <p>A title you imported a set for follows that set: the creator's changes come in on their own.</p>
      <label v-if="isTv" class="g-opt"><input type="checkbox" :checked="p.fillFollowedGaps" @change="plan = { ...plan, fillFollowedGaps: chk($event) }" />
        <span>Fill new seasons and episodes the set doesn't have yet<span class="g-sub">They're made with your presets until the creator adds theirs, then replaced. Shows you imported with Batch Edit and a Fill with choice use that choice instead.</span></span></label>
      <label v-if="anyMediux" class="g-opt"><input type="checkbox" :checked="!!p.oneCreator" @change="plan = { ...plan, oneCreator: chk($event) }" />
        <span>For MediUX (auto pick), keep a title's pieces from one creator when possible<span class="g-sub">Off: each piece comes from your best-ranked creator that has it, so one show can mix creators.</span></span></label>
    </template>

    <template v-else-if="step === 'rules'">
      <h3>Some {{ kind }} need something different?</h3>
      <p>A rule gives the {{ kind }} with a {{ hasPlex ? 'Plex label or a ' : '' }}Radarr/Sonarr tag their own plan, for example Keep the server's poster for {{ kind }} another app looks after. Rules are in this window's Rules section, after Artwork.</p>
      <p class="g-note">{{ ruleCount ? `This library has ${ruleCount} rule${ruleCount === 1 ? '' : 's'}. ` : '' }}A rule wins over the library for the pieces it sets, and a plan set by hand in a title's window wins over both.</p>
    </template>

    <template v-else-if="step === 'summary'">
      <h3>Here's what {{ libraryName || 'this library' }} will do</h3>
      <ul class="g-summary">
        <li v-for="(l, i) in lines" :key="i">{{ l }}</li>
      </ul>
      <p class="g-note">"Use these choices" fills in the Artwork box. Press Save Changes to keep them. For {{ kind }} you already have, Batch Edit sends backdrops{{ hasThumb ? (isTv ? ', thumb art and title cards' : ' and thumb art') : isTv ? ' and title cards' : '' }} in one go.</p>
    </template>
  </GuideShell>
</template>
