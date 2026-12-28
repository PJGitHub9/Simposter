<script setup lang="ts">
// pr-116 edits: a walkthrough of Batch Edit's Import from MediUX, one question
// at a time, like the poster setup guide. "Use these choices" fills in the
// form; nothing is sent until Import is pressed.
import { computed, reactive, ref } from 'vue'
import GuideShell from '@/components/common/GuideShell.vue'
import { APPLY_LABELS, type ApplyPiece, type PosterPreset } from '@/services/titleWindow'
import type { ThumbPresetRef } from '@/services/thumbPresets'
import { describeChoices, type BatchChoices } from '@/services/batchGuide'
import { useServerKinds } from '@/composables/useServerKinds'


const { thumbElsewhere } = useServerKinds()
const props = defineProps<{
  start: BatchChoices
  mediaType: 'movie' | 'tv'
  titleCount: number
  ranking: string[]
  posterPresets: PosterPreset[]
  cardPresets: { id: string; name: string; overlays: boolean }[]
  thumbPresets?: ThumbPresetRef[]
  // v2.2.0-beta.12: the pieces this library's servers take.
  availablePieces?: ApplyPiece[]
}>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'apply', c: BatchChoices): void }>()

const c = reactive<BatchChoices>(JSON.parse(JSON.stringify(props.start)))
const isTv = computed(() => props.mediaType === 'tv')
const kind = computed(() => (isTv.value ? 'shows' : 'movies'))
const allPieces = computed<ApplyPiece[]>(() => (['poster', 'logo', 'backdrop', 'square_art', 'thumb', 'title_card'] as ApplyPiece[])
  .filter(p => p !== 'title_card' || isTv.value)
  .filter(p => !props.availablePieces || props.availablePieces.includes(p)))
function toggle(p: ApplyPiece) {
  c.pieces = c.pieces.includes(p) ? c.pieces.filter(x => x !== p) : [...c.pieces, p]
}
const has = (p: ApplyPiece) => c.pieces.includes(p)
const fillOn = computed(() => c.fillFound || c.fillNoSet)
const fillPieces = computed(() => has('poster') || has('backdrop') || has('thumb') || (isTv.value && has('title_card')))
const overlayPresets = computed(() => props.posterPresets.filter(p => p.has_overlays))
const cardOverlayPresets = computed(() => props.cardPresets.filter(p => p.overlays))

type Step = 'intro' | 'whose' | 'pieces' | 'gaps' | 'noset' | 'fillwith' | 'before' | 'overlays' | 'summary'
const steps = computed<Step[]>(() => {
  const s: Step[] = ['intro', 'whose', 'pieces', 'gaps', 'noset']
  if (fillOn.value && fillPieces.value) s.push('fillwith')
  s.push('before')
  if (has('poster') || (isTv.value && has('title_card'))) s.push('overlays')
  s.push('summary')
  return s
})
const step = ref<Step>('intro')
const idx = computed(() => Math.max(0, steps.value.indexOf(step.value)))
const next = () => { step.value = steps.value[Math.min(idx.value + 1, steps.value.length - 1)]! }
const back = () => { step.value = steps.value[Math.max(idx.value - 1, 0)]! }
const canNext = computed(() => {
  if (step.value === 'whose') return c.source !== 'creator' || !!c.creator.trim()
  if (step.value === 'pieces') return c.pieces.length > 0
  return true
})

function fillName(v: string, piece: 'poster' | 'backdrop' | 'card' | 'thumb'): string {
  if (v === 'server') return 'the server\'s'
  if (v === 'library') return 'rule or library choice'
  if (v === 'tmdb') return 'TMDb textless'
  if (piece === 'thumb') return (props.thumbPresets || []).find(p => `preset:${p.id}` === v)?.name || 'a thumb art preset'
  if (piece === 'card') return props.cardPresets.find(p => `preset:${p.id}` === v)?.name || 'a title card preset'
  return props.posterPresets.find(p => `preset:${p.template_id}:${p.preset_id}` === v)?.preset_name || 'a preset'
}
const pieceList = computed(() => allPieces.value.filter(has).map(p =>
  p === 'poster' && isTv.value ? 'poster and season posters' : APPLY_LABELS[p].toLowerCase()).join(', '))
const lines = computed<string[]>(() => describeChoices(c, {
  isTv: isTv.value,
  titleCount: props.titleCount,
  ranking: props.ranking,
  pieceNames: pieceList.value,
  fillName,
  posterOverlayName: overlayPresets.value.find(p => `${p.template_id}:${p.preset_id}` === c.posterOverlay)?.preset_name || '',
  cardOverlayName: cardOverlayPresets.value.find(p => p.id === c.cardOverlay)?.name || '',
}))
</script>

<template>
  <GuideShell title="Import from MediUX" :index="idx" :count="steps.length" :can-next="canNext"
              finish-label="Use these choices" @close="emit('close')" @back="back" @next="next" @finish="emit('apply', { ...c, creator: c.creator.trim() })">
    <template v-if="step === 'intro'">
      <h3>Give {{ titleCount }} {{ titleCount === 1 ? kind.replace(/s$/, '') : kind }} a MediUX set</h3>
      <p v-if="!titleCount" class="g-warn">No {{ kind }} are selected yet. Close this, tick the {{ kind }} in the list, then walk through it again.</p>
      <p>Each selected title gets a creator's set and follows it, so their changes come in on their own. A few questions set up the import; you can check the form before pressing Import.</p>
      <p class="g-note">Following keeps one set per title. If you'd rather have each piece from whichever of your ranked creators has it, and move up when a better one posts it, use Set poster plan… → MediUX (auto pick) instead. Nothing to import then.</p>
    </template>

    <template v-else-if="step === 'whose'">
      <h3>Whose sets?</h3>
      <label class="g-opt" :class="{ off: !ranking.length }"><input v-model="c.source" type="radio" value="ranking" :disabled="!ranking.length" />
        <span>Your creator order<span class="g-sub">Only your ranked creators, unless you tick the box below. {{ ranking.length ? ranking.map((x, i) => `${i + 1}. ${x}`).join('  ') : 'No creators ranked yet (Settings → Sources).' }}</span></span></label>
      <label v-if="c.source === 'ranking'" class="g-opt g-row"><input v-model="c.fallbackPopular" type="checkbox" />
        <span>If none of them has a set for a title, use its most popular set</span></label>
      <label class="g-opt"><input v-model="c.source" type="radio" value="creator" />
        <span>One creator<span class="g-sub">The same creator for every title. These count as sets you picked yourself, so the higher-ranked creator switch leaves them unless "Sets I picked myself too" is on.</span></span></label>
      <div v-if="c.source === 'creator'" class="g-row"><span>MediUX user name</span><input v-model="c.creator" class="g-input" aria-label="Creator" /></div>
      <label class="g-opt"><input v-model="c.source" type="radio" value="popular" />
        <span>Each title's most popular set</span></label>
    </template>

    <template v-else-if="step === 'pieces'">
      <h3>Which pieces?</h3>
      <label v-for="pc in allPieces" :key="pc" class="g-opt"><input type="checkbox" :checked="has(pc)" @change="toggle(pc)" />
        <span>{{ APPLY_LABELS[pc] }}<span v-if="pc === 'poster' && isTv" class="g-sub">Includes the season posters.</span><span v-if="pc === 'backdrop'" class="g-sub">The wide background, on every server.</span><span v-if="pc === 'thumb'" class="g-sub">The wide tile Jellyfin and Emby show in rows.{{ thumbElsewhere }}</span><span v-if="pc === 'square_art'" class="g-sub">Plex.</span></span></label>
      <p class="g-note">Each title gets the ticked pieces its set has. The next questions say what happens to the rest.</p>
    </template>

    <template v-else-if="step === 'gaps'">
      <h3>When a set is missing a piece</h3>
      <p>Sets often lack something: {{ isTv ? 'a season poster, a backdrop, a few title cards' : 'a backdrop or a logo' }}.</p>
      <label v-if="c.source === 'ranking'" class="g-opt"><input v-model="c.fillOthers" type="checkbox" />
        <span>Try my other creators first<span class="g-sub">The next creator in your order that has the piece sends it, and that piece follows their set.</span></span></label>
      <label class="g-opt"><input v-model="c.fillFound" type="radio" :value="true" />
        <span>Fill it for now<span class="g-sub">You pick what fills it in a moment. The creator's piece replaces it once they add it.{{ isTv ? ' New seasons and episodes get the same fill when they arrive.' : '' }}</span></span></label>
      <label class="g-opt"><input v-model="c.fillFound" type="radio" :value="false" />
        <span>Leave it as the server has it</span></label>
      <p class="g-warn">{{ isTv ? 'A show can end up with mixed title cards or season posters.' : 'A movie can end up with pieces that don\'t match.' }} Choose Leave it if everything should match.</p>
    </template>

    <template v-else-if="step === 'noset'">
      <h3>When no set is found for a title</h3>
      <label class="g-opt"><input v-model="c.fillNoSet" type="radio" :value="false" />
        <span>Skip it<span class="g-sub">It stays as it is. Run Batch Edit again later to catch new sets.</span></span></label>
      <label class="g-opt"><input v-model="c.fillNoSet" type="radio" :value="true" />
        <span>Fill it now and keep looking<span class="g-sub">Simposter looks for a set each day{{ isTv ? ' and when a new episode arrives' : '' }}, and the first one found replaces the fillers.</span></span></label>
    </template>

    <template v-else-if="step === 'fillwith'">
      <h3>Fill with</h3>
      <p>What goes in the gaps until a creator has the piece.</p>
      <div v-if="has('poster')" class="g-row">
        <span>{{ isTv ? 'Posters and season posters' : 'Poster' }}</span>
        <select v-model="c.fillPoster" aria-label="Fill posters with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option v-for="pp in posterPresets" :key="`${pp.template_id}:${pp.preset_id}`" :value="`preset:${pp.template_id}:${pp.preset_id}`">{{ pp.preset_name }}</option>
        </select>
      </div>
      <div v-if="has('backdrop')" class="g-row">
        <span>Backdrop</span>
        <select v-model="c.fillBackdrop" aria-label="Fill the backdrop with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option value="tmdb">TMDb (textless)</option>
        </select>
      </div>
      <div v-if="has('thumb')" class="g-row">
        <span>Thumb art</span>
        <select v-model="c.fillThumb" aria-label="Fill thumb art with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option v-for="tp in thumbPresets || []" :key="tp.id" :value="`preset:${tp.id}`">{{ tp.name || tp.id }}</option>
        </select>
      </div>
      <div v-if="isTv && has('title_card')" class="g-row">
        <span>Title cards</span>
        <select v-model="c.fillCards" aria-label="Fill title cards with">
          <option value="server">Keep the server's</option>
          <option value="library">The rule's or library's choice</option>
          <option v-for="cp in cardPresets" :key="cp.id" :value="`preset:${cp.id}`">{{ cp.name }}</option>
        </select>
      </div>
      <p class="g-note">"The rule's or library's choice" is the Until then choice in the library's Artwork or a matching rule.<template v-if="allPieces.includes('thumb')"> Thumb art goes to Jellyfin and Emby only.</template> {{ allPieces.includes('square_art') ? 'Logo and square art keep' : 'The logo keeps' }} the server's.</p>
    </template>

    <template v-else-if="step === 'before'">
      <h3>{{ kind[0]!.toUpperCase() + kind.slice(1) }} that already have MediUX artwork</h3>
      <label class="g-opt"><input v-model="c.before" type="radio" value="skip" />
        <span>Leave titles that follow a set as they are<span class="g-sub">Good for running over a whole library again to catch new titles.</span></span></label>
      <label class="g-opt"><input v-model="c.before" type="radio" value="replace" />
        <span>Give them the new set where it has pieces<span class="g-sub">Pieces you stopped or replaced by hand stay as they are.</span></span></label>
      <label class="g-opt" :class="{ off: !fillOn }"><input v-model="c.before" type="radio" value="startover" :disabled="!fillOn" />
        <span>Start over with these choices<span class="g-sub">{{ fillOn ? (isTv ? 'As if nothing was sent before. Title cards you picked by hand are kept.' : 'As if nothing was sent before.') : 'Needs a fill: go back and choose Fill it for now, or Fill it now and keep looking.' }}</span></span></label>
      <label class="g-opt"><input v-model="c.includeAutoPick" type="checkbox" />
        <span>Include titles on MediUX (auto pick)<span class="g-sub">{{ c.includeAutoPick ? 'They follow the set from now on, instead of auto pick.' : 'Left alone: auto pick already sends each piece from your best-ranked creator.' }}</span></span></label>
    </template>

    <template v-else-if="step === 'overlays'">
      <h3>Overlays</h3>
      <div v-if="has('poster')" class="g-row">
        <span>Posters</span>
        <select v-model="c.posterOverlay" aria-label="Poster overlays">
          <option value="">None, as the creator made them</option>
          <option v-for="pp in overlayPresets" :key="`${pp.template_id}:${pp.preset_id}`" :value="`${pp.template_id}:${pp.preset_id}`">Overlays from {{ pp.preset_name }}</option>
        </select>
      </div>
      <div v-if="isTv && has('title_card')" class="g-row">
        <span>Title cards</span>
        <select v-model="c.cardOverlay" aria-label="Title card overlays">
          <option value="show">Each show's own (its rule or library)</option>
          <option value="">None</option>
          <option v-for="cp in cardOverlayPresets" :key="cp.id" :value="cp.id">Overlays from {{ cp.name }}</option>
        </select>
      </div>
      <p class="g-note">Overlays are drawn on the creator's artwork and kept up to date by Overlay Refresh.</p>
    </template>

    <template v-else-if="step === 'summary'">
      <h3>Here's what the import will do</h3>
      <ul class="g-summary">
        <li v-for="(l, i) in lines" :key="i">{{ l }}</li>
      </ul>
      <p class="g-note">"Use these choices" fills in the form. Nothing is sent until you press Import.</p>
    </template>
  </GuideShell>
</template>
