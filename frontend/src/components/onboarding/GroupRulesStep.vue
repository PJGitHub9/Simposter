<script setup lang="ts">
// Setup wizard step: per library group, its artwork plan (v1.9.96, the same
// editor as Settings -> Libraries), which Radarr (movies) / Sonarr (TV) it
// uses (ticked on the Radarr & Sonarr step since v1.9.156, shown here and
// written with the rest) and its poster mode rules (Plex label / Radarr-Sonarr
// tag -> Overlay only or Leave alone). Only groups whose plan, link or rules
// were changed are written.
import { computed, onMounted, reactive, ref } from 'vue'
import { useSettingsStore, type PosterModeRule, type RulePosterMode, type ArtPlan, type LibraryGroup } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import PosterModeRules from '@/components/settings/PosterModeRules.vue'
import ArtPlanEditor from '@/components/settings/ArtPlanEditor.vue'
import LibraryArtGuide from '@/components/settings/LibraryArtGuide.vue'
import { loadThumbPresets, loadCardPresets, loadPosterPresets, type ThumbPresetRef } from '@/services/thumbPresets'
import { ARR_NONE, arrDisplayName, libraryArrId } from '@/services/arrWebhook'

// links (v1.9.156): each library's Radarr/Sonarr from the Radarr & Sonarr
// step, by library id ("none": ticked on none). A library left out keeps its
// saved link, or the first enabled one.
// extras (v1.9.139): the Look step's ticks for title cards, thumb art and
// backdrops, used in the plan of a group made in this wizard.
type Extras = { titlecards: boolean; thumb: boolean; backdrop: boolean }
const props = defineProps<{ links?: Record<string, string>; presetId?: string; keepLinks?: boolean; extras?: Extras
  // v1.9.165: the preset in each Radarr/Sonarr's older webhook, by its id.
  oldPresets?: Record<string, { templateId: string; presetId: string }> }>()

const settings = useSettingsStore()
const apiBase = getApiBase()

type Local = { link: string; rules: PosterModeRule[]; labels: string[]; plan: ArtPlan; planTouched: boolean }
const posterPresets = ref<ThumbPresetRef[]>([])
const thumbPresets = ref<ThumbPresetRef[]>([])
const cardPresets = ref<ThumbPresetRef[]>([])

// A group made in this wizard has no plan from the server yet: the one
// Settings would show for it (Simposter design with the wizard's preset,
// posters sent automatically, also after scans).
// Thumb art is used by Jellyfin and Emby, and by Silo when it takes thumb art
// as its backdrop (v1.9.140).
const hasThumbServer = (g: LibraryGroup) => g.members.some(m => {
  const srv = settings.mediaServers.value.find(x => x.id === m.serverId) as { type?: string; thumbArtAsBackdrop?: boolean } | undefined
  return ['jellyfin', 'emby'].includes(srv?.type || '') || (srv?.type === 'silo' && !!srv.thumbArtAsBackdrop)
})
const extrasFor = (g: LibraryGroup) => ({
  titlecard: g.mediaType === 'tv' && !!props.extras?.titlecards,
  thumb: hasThumbServer(g) && !!props.extras?.thumb,
  backdrop: !!props.extras?.backdrop,
})
const startPlan = (g: LibraryGroup): ArtPlan => {
  if (g.artPlan) return JSON.parse(JSON.stringify(g.artPlan))
  const preset = props.presetId || null
  const x = extrasFor(g)
  return {
    scan: true, fillFollowedGaps: false, oneCreator: false,
    poster: { auto: true, source: 'design', templateId: preset ? 'uniformlogo' : null, presetId: preset, overlays: false, waiting: 'server' },
    season: { source: 'series' },
    thumb: { auto: x.thumb, source: 'design', presetId: null },
    backdrop: { auto: x.backdrop, source: 'tmdb', waiting: 'tmdb' },
    titlecard: { auto: x.titlecard, source: 'design', presetId: null, waiting: 'server' },
  }
}
const local = reactive<Record<string, Local>>({})

const groups = computed(() => settings.libraryGroups.value.filter(g => g.members.length > 0))
// Any Radarr (movies) / Sonarr (TV) connected.
const hasArrKind = (type: 'movie' | 'tv') => settings.arrInstances.value.some(i => i.type === (type === 'tv' ? 'sonarr' : 'radarr'))
const arrOf = (id: string) => settings.arrInstances.value.find(i => i.id === id)
const plexMember = (id: string) => groups.value.find(g => g.id === id)?.members.find(m => m.serverId === 'plex-1')

// Each library uses exactly one Radarr/Sonarr (v1.9.145): as ticked on the
// Radarr & Sonarr step, else its saved link, else the first enabled one, the
// same one its webhook already came from.
const startLink = (g: { id: string; mediaType: 'movie' | 'tv'; arrInstanceId?: string | null }) => {
  const picked = props.links?.[g.id]
  if (picked === ARR_NONE || (picked && arrOf(picked))) return picked
  if (g.arrInstanceId && arrOf(g.arrInstanceId)) return g.arrInstanceId
  return libraryArrId(g, settings.arrInstances.value)
}
// The Radarr/Sonarr a library uses here, or none.
const linkedArr = (id: string) => {
  const link = local[id]?.link
  return link && link !== ARR_NONE ? arrOf(link) : undefined
}

const loadLabels = async (groupId: string, libraryId: string, type: 'movie' | 'tv') => {
  try {
    const path = type === 'tv' ? 'tv-shows' : 'movies'
    const res = await fetch(`${apiBase}/api/${path}/labels/all?library_id=${encodeURIComponent(libraryId)}`)
    if (res.ok) local[groupId]!.labels = (await res.json())?.labels || []
  } catch { /* suggestions only */ }
}

onMounted(() => {
  for (const g of groups.value) {
    // A new group with a Look step extra ticked keeps that plan even if it isn't opened here.
    const x = extrasFor(g)
    local[g.id] = { link: startLink(g), rules: JSON.parse(JSON.stringify(g.posterModeRules || [])), labels: [],
                    plan: startPlan(g), planTouched: !g.artPlan && (x.titlecard || x.thumb || x.backdrop) }
    const plex = plexMember(g.id)
    if (plex) void loadLabels(g.id, plex.libraryId, g.mediaType)
  }
  void loadPosterPresets().then(l => { posterPresets.value = l })
  void loadExtraPresets()
})

// v1.9.140: a fresh read (the wizard imported presets moments ago, and the
// shared lists may have been read before that). A new group with title cards
// or thumb art ticked gets the first such preset; with none, that piece is off.
const loadExtraPresets = async () => {
  try {
    const d = await (await fetch(`${apiBase}/api/presets?include_thumb=1`)).json()
    cardPresets.value = d?.titlecard?.presets || []
    thumbPresets.value = d?.thumbart?.presets || []
  } catch {
    cardPresets.value = await loadCardPresets()
    thumbPresets.value = await loadThumbPresets()
  }
  for (const g of groups.value) {
    const l = local[g.id]
    if (!l || g.artPlan) continue
    const tc = l.plan.titlecard
    if (tc.auto && !tc.presetId) l.plan.titlecard = cardPresets.value[0] ? { ...tc, presetId: cardPresets.value[0].id } : { ...tc, auto: false }
    const th = l.plan.thumb
    if (th.auto && !th.presetId) l.plan.thumb = thumbPresets.value[0] ? { ...th, presetId: thumbPresets.value[0].id } : { ...th, auto: false }
  }
}

const onPlan = (id: string, plan: ArtPlan) => {
  const l = local[id]
  if (!l) return
  l.plan = plan
  l.planTouched = true
}
// Poster mode default the plan stands for (as LibraryGroupCard.onArtPlan).
const modeOf = (plan: ArtPlan): RulePosterMode | null => {
  const po = plan.poster
  return (po.source === 'mediux' ? (po.overlays ? 'mediux_overlay' : 'mediux')
    : po.source === 'server' ? (po.overlays ? 'overlay_only' : 'leave_alone') : null) as RulePosterMode | null
}

// One line per library (v1.9.139): what it gets, with Walk me through it and
// Edit for the full editor and rules.
const editing = ref<Record<string, boolean>>({})
const guideFor = ref<string | null>(null)
const guideGroup = computed(() => groups.value.find(g => g.id === guideFor.value) || null)
const presetName = (list: ThumbPresetRef[], t?: string | null, id?: string | null) => {
  if (!id) return ''
  const key = t ? `${t}:${id}` : id
  return list.find(x => x.id === key || x.id === id)?.name || id
}
// v1.9.165: Simposter design with no design preset. Its older webhook's preset
// is copied to it when its own webhook is added; with none, nothing can be drawn.
const noDesign = (g: LibraryGroup) => {
  const po = local[g.id]?.plan.poster
  return !!po && po.source === 'design' && po.auto && !po.presetId
}
const oldPresetName = (g: LibraryGroup) => {
  const p = noDesign(g) ? props.oldPresets?.[linkedArr(g.id)?.id || ''] : undefined
  return p ? posterPresets.value.find(x => x.id === `${p.templateId}:${p.presetId}` || x.id === p.presetId)?.name || '' : ''
}
// (A new install's libraries get the Look step's preset when the wizard saves.)
const needsPreset = (g: LibraryGroup) => noDesign(g) && !(props.presetId && !props.keepLinks) && !oldPresetName(g) && (!!linkedArr(g.id) || !!local[g.id]?.plan.scan)
const summary = (g: LibraryGroup): string[] => {
  const pl = local[g.id]?.plan
  if (!pl) return []
  const po = pl.poster
  const ov = po.overlays ? ' + overlays' : ''
  const out = [po.source === 'mediux' ? `Posters: MediUX${ov}`
    : po.source === 'server' ? (po.overlays ? "Posters: the server's + overlays" : "Posters: the server's")
    : `Posters: ${presetName(posterPresets.value, po.templateId, po.presetId) || (oldPresetName(g) ? `${oldPresetName(g)} (from its older webhook)` : 'Simposter design')}`]
  if (g.mediaType === 'tv' && pl.titlecard.auto) out.push(pl.titlecard.source === 'mediux' ? 'Title cards: MediUX' : 'Title cards')
  if (pl.thumb.auto && hasThumbServer(g)) out.push('Thumb art')
  if (pl.backdrop.auto) out.push(pl.backdrop.source === 'mediux' ? 'Backdrops: MediUX' : 'Backdrops')
  const arr = linkedArr(g.id)
  if (arr) out.push(arrDisplayName(arr))
  else if (local[g.id]?.link === ARR_NONE) out.push(`No ${g.mediaType === 'tv' ? 'Sonarr' : 'Radarr'}`)
  const n = local[g.id]?.rules.length || 0
  if (n) out.push(`${n} rule${n === 1 ? '' : 's'}`)
  return out
}
const onGuide = (plan: ArtPlan) => {
  if (guideFor.value) onPlan(guideFor.value, plan)
  guideFor.value = null
}

// MediUX (v1.9.139): a library that uses it switches MediUX on, with up to 5
// creators. None is fine: each title then takes its most popular set.
const usesMediux = (pl?: ArtPlan) => !!pl && (pl.poster.source === 'mediux' || pl.backdrop.source === 'mediux'
  || pl.titlecard.source === 'mediux' || pl.thumb.source === 'mediux')
const anyMediux = computed(() => groups.value.some(g => usesMediux(local[g.id]?.plan)))
const creators = ref<string[]>([...(settings.mediux.value?.creatorRanking || [])])
const newCreator = ref('')
const addCreator = () => {
  const name = newCreator.value.trim()
  newCreator.value = ''
  if (!name || creators.value.length >= 5 || creators.value.some(c => c.toLowerCase() === name.toLowerCase())) return
  creators.value = [...creators.value, name]
}
const mediuxChanged = () => anyMediux.value && (!settings.mediux.value?.enabled
  || JSON.stringify(creators.value) !== JSON.stringify(settings.mediux.value?.creatorRanking || []))

const linkChanged = (g: { id: string; arrInstanceId?: string | null }) =>
  (local[g.id]?.link || null) !== (g.arrInstanceId || null)
const rulesChanged = (g: { id: string; posterModeRules?: PosterModeRule[] }) =>
  JSON.stringify(local[g.id]?.rules || []) !== JSON.stringify(g.posterModeRules || [])

const changed = () => mediuxChanged() || groups.value.some(g => local[g.id] && (linkChanged(g) || rulesChanged(g) || local[g.id]!.planTouched))
/** Groups whose artwork plan was edited here (the wizard's own auto-generate
 *  defaults leave them alone). */
const planGroupIds = (): string[] => groups.value.filter(g => local[g.id]?.planTouched).map(g => g.id)

/** Write changed links/rules into the settings store. Returns the ids of groups
 *  whose rules changed (to re-check which titles they match). */
const apply = (): string[] => {
  const ruleIds: string[] = []
  if (mediuxChanged()) settings.mediux.value = { ...settings.mediux.value, enabled: true, creatorRanking: [...creators.value] }
  settings.libraryGroups.value = settings.libraryGroups.value.map(g => {
    const l = local[g.id]
    if (!l) return g
    const next = { ...g }
    if (linkChanged(g)) next.arrInstanceId = l.link || null
    if (l.planTouched) {
      next.artPlan = l.plan
      next.posterModeDefault = modeOf(l.plan)
    }
    if (rulesChanged(g)) {
      next.posterModeRules = l.rules
      ruleIds.push(g.id)
    }
    return next
  })
  return ruleIds
}

defineExpose({ apply, changed, planGroupIds })
</script>

<template>
  <div class="ob-form">
    <p class="ob-hint-text" style="margin-top: 0;">
      <template v-if="keepLinks">Each library keeps its current plan until you change it here.</template>
      <template v-else>Each library starts with the look you picked.</template> Walk me through it asks one question at a time,
      and Edit shows every setting and the rules. You can change all of this later in Settings → Libraries.
    </p>
    <div v-for="g in groups" :key="g.id" class="ob-server-form">
      <div class="gr-row">
        <div class="gr-text">
          <div class="ob-server-heading" style="cursor: default;">
            {{ g.name }} <span class="ob-optional">{{ g.mediaType === 'tv' ? 'TV' : 'Movies' }}</span>
          </div>
          <div class="gr-sum">{{ summary(g).join(' · ') }}</div>
          <div v-if="needsPreset(g)" class="gr-warn">No design preset, so new titles get no poster. Press Edit and pick one under Poster.</div>
        </div>
        <div class="gr-btns">
          <button type="button" class="ob-btn-ghost gr-btn" @click="guideFor = g.id">Walk me through it</button>
          <button type="button" class="ob-btn-ghost gr-btn" :aria-expanded="!!editing[g.id]"
                  @click="editing = { ...editing, [g.id]: !editing[g.id] }">{{ editing[g.id] ? 'Done' : 'Edit' }}</button>
        </div>
      </div>
      <template v-if="local[g.id] && editing[g.id]">
        <div class="ob-sub-head">Artwork</div>
        <ArtPlanEditor
          :model-value="local[g.id]!.plan"
          :is-tv="g.mediaType === 'tv'"
          :poster-presets="posterPresets"
          :thumb-presets="thumbPresets"
          :card-presets="cardPresets"
          :has-thumb="hasThumbServer(g)"
          @update:model-value="onPlan(g.id, $event)"
        />
        <div v-if="hasArrKind(g.mediaType)" class="ob-key-row">
          <label class="ob-label">{{ g.mediaType === 'tv' ? 'Sonarr' : 'Radarr' }}</label>
          <div class="gr-arr">{{ linkedArr(g.id) ? arrDisplayName(linkedArr(g.id)!) : 'None' }}</div>
          <p class="ob-hint-text">It sends this library's webhook, and rules can use its tags. To change it, go Back to the Radarr &amp; Sonarr step and tick the library there.</p>
        </div>
        <div v-if="linkedArr(g.id) || plexMember(g.id)" class="ob-sub-head">Rules</div>
        <PosterModeRules
          :group-id="g.id"
          :rules="local[g.id]!.rules"
          :available-labels="local[g.id]!.labels"
          :has-plex="!!plexMember(g.id)"
          :arr-label="g.mediaType === 'tv' ? 'Sonarr' : 'Radarr'"
          :arr-instance-id="linkedArr(g.id)?.id || null"
          @update:rules="local[g.id]!.rules = $event"
        />
      </template>
    </div>

    <div v-if="anyMediux" class="ob-server-form">
      <div class="ob-server-heading" style="cursor: default;">MediUX creators <span class="ob-optional">optional</span></div>
      <p class="ob-hint-text" style="margin-top: 4px;">
        A library above uses MediUX, so MediUX is switched on. Add up to 5 creators you like, best first.
        With none, each title takes its most popular MediUX set.
      </p>
      <div v-if="creators.length" class="gr-chips">
        <span v-for="(c, i) in creators" :key="c" class="gr-chip">{{ i + 1 }}. {{ c }}
          <button type="button" class="gr-chip-x" :aria-label="`Remove ${c}`" @click="creators = creators.filter((_, j) => j !== i)">×</button>
        </span>
      </div>
      <div v-if="creators.length < 5" class="ob-key-row">
        <input v-model="newCreator" class="ob-input" placeholder="MediUX user name" @keydown.enter.prevent="addCreator" />
        <button type="button" class="ob-btn-ghost gr-btn" :disabled="!newCreator.trim()" @click="addCreator">Add</button>
      </div>
    </div>

    <LibraryArtGuide
      v-if="guideGroup && local[guideGroup.id]"
      :model-value="local[guideGroup.id]!.plan"
      :is-tv="guideGroup.mediaType === 'tv'"
      :library-name="guideGroup.name"
      :poster-presets="posterPresets"
      :thumb-presets="thumbPresets"
      :card-presets="cardPresets"
      :has-thumb="hasThumbServer(guideGroup)"
      :rule-count="local[guideGroup.id]!.rules.length"
      @close="guideFor = null"
      @apply="onGuide"
    />
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
select.ob-input { appearance: auto; }
.gr-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.gr-text { flex: 1; min-width: 180px; }
.gr-sum { font-size: 12px; color: var(--text-secondary); margin-top: 2px; }

.gr-warn { font-size: 12px; color: #f5a524; margin-top: 2px; }
:root[data-theme='light'] .gr-warn { color: color-mix(in srgb, #f5a524 55%, black); }
.gr-btns { display: flex; gap: 6px; flex-shrink: 0; }
.gr-btn { padding: 5px 10px; font-size: 12px; }
.gr-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0; }
.gr-chip { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 999px; font-size: 12px;
  background: color-mix(in srgb, var(--accent, #6366f1) 14%, transparent); color: var(--text-primary); }
.gr-chip-x { background: none; border: none; color: inherit; cursor: pointer; padding: 0 2px; font-size: 14px; line-height: 1; }
.gr-arr { font-size: 13px; color: var(--text-primary); }
.ob-sub-head { margin: 10px 0 2px; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted, var(--text-secondary)); }
</style>
