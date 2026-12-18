<script setup lang="ts">
// Setup wizard step: per library group, its artwork plan (v1.9.96, the same
// editor as Settings -> Libraries), which Radarr (movies) / Sonarr (TV) it
// uses and its poster mode rules (Plex label / Radarr-Sonarr tag ->
// Overlay only or Leave alone). Only groups whose plan, link or rules were
// changed here are written.
import { computed, onMounted, reactive, ref } from 'vue'
import { useSettingsStore, type PosterModeRule, type RulePosterMode, type ArtPlan, type LibraryGroup } from '@/stores/settings'
import { getApiBase } from '@/services/apiBase'
import PosterModeRules from '@/components/settings/PosterModeRules.vue'
import ArtPlanEditor from '@/components/settings/ArtPlanEditor.vue'
import { loadThumbPresets, loadCardPresets, loadPosterPresets, type ThumbPresetRef } from '@/services/thumbPresets'

// keepLinks (v2 tour): start from each group's saved Radarr/Sonarr link, even
// when it has none, so stepping through changes nothing.
const props = defineProps<{ defaults: { radarr: string | null; sonarr: string | null }; presetId?: string; keepLinks?: boolean }>()

const settings = useSettingsStore()
const apiBase = getApiBase()

type Local = { link: string; rules: PosterModeRule[]; labels: string[]; plan: ArtPlan; planTouched: boolean }
const posterPresets = ref<ThumbPresetRef[]>([])
const thumbPresets = ref<ThumbPresetRef[]>([])
const cardPresets = ref<ThumbPresetRef[]>([])

// A group made in this wizard has no plan from the server yet: the one
// Settings would show for it (Simposter design with the wizard's preset,
// posters sent automatically, also after scans).
const startPlan = (g: LibraryGroup): ArtPlan => {
  if (g.artPlan) return JSON.parse(JSON.stringify(g.artPlan))
  const preset = props.presetId || null
  return {
    scan: true, fillFollowedGaps: false, oneCreator: false,
    poster: { auto: true, source: 'design', templateId: preset ? 'uniformlogo' : null, presetId: preset, overlays: false, waiting: 'server' },
    season: { source: 'series' },
    thumb: { auto: false, source: 'design', presetId: null },
    backdrop: { auto: false, source: 'tmdb', waiting: 'tmdb' },
    titlecard: { auto: false, source: 'design', presetId: null, waiting: 'server' },
  }
}
const local = reactive<Record<string, Local>>({})

const groups = computed(() => settings.libraryGroups.value.filter(g => g.members.length > 0))
const instancesFor = (type: 'movie' | 'tv') =>
  settings.arrInstances.value.filter(i => i.enabled !== false && i.type === (type === 'tv' ? 'sonarr' : 'radarr'))
const plexMember = (id: string) => groups.value.find(g => g.id === id)?.members.find(m => m.serverId === 'plex-1')

const startLink = (g: { mediaType: 'movie' | 'tv'; arrInstanceId?: string | null }) => {
  if (g.arrInstanceId || props.keepLinks) return g.arrInstanceId || ''
  const list = instancesFor(g.mediaType)
  const d = g.mediaType === 'tv' ? props.defaults.sonarr : props.defaults.radarr
  if (d && list.some(i => i.id === d)) return d
  return list[0]?.id || ''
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
    local[g.id] = { link: startLink(g), rules: JSON.parse(JSON.stringify(g.posterModeRules || [])), labels: [],
                    plan: startPlan(g), planTouched: false }
    const plex = plexMember(g.id)
    if (plex) void loadLabels(g.id, plex.libraryId, g.mediaType)
  }
  void loadPosterPresets().then(l => { posterPresets.value = l })
  void loadThumbPresets().then(l => { thumbPresets.value = l })
  void loadCardPresets().then(l => { cardPresets.value = l })
})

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

const linkChanged = (g: { id: string; arrInstanceId?: string | null }) =>
  (local[g.id]?.link || null) !== (g.arrInstanceId || null)
const rulesChanged = (g: { id: string; posterModeRules?: PosterModeRule[] }) =>
  JSON.stringify(local[g.id]?.rules || []) !== JSON.stringify(g.posterModeRules || [])

const changed = () => groups.value.some(g => local[g.id] && (linkChanged(g) || rulesChanged(g) || local[g.id]!.planTouched))
/** Groups whose artwork plan was edited here (the wizard's own auto-generate
 *  defaults leave them alone). */
const planGroupIds = (): string[] => groups.value.filter(g => local[g.id]?.planTouched).map(g => g.id)

/** Write changed links/rules into the settings store. Returns the ids of groups
 *  whose rules changed (to re-check which titles they match). */
const apply = (): string[] => {
  const ruleIds: string[] = []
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
      Rules (optional) let another app keep some posters, matched by a Plex label or a Radarr or
      Sonarr tag. You can change all of this later in Settings → Libraries.
    </p>
    <div v-for="g in groups" :key="g.id" class="ob-server-form">
      <div class="ob-server-heading" style="cursor: default;">
        {{ g.name }} <span class="ob-optional">{{ g.mediaType === 'tv' ? 'TV' : 'Movies' }}</span>
      </div>
      <template v-if="local[g.id]">
        <div class="ob-sub-head">Artwork</div>
        <ArtPlanEditor
          :model-value="local[g.id]!.plan"
          :is-tv="g.mediaType === 'tv'"
          :poster-presets="posterPresets"
          :thumb-presets="thumbPresets"
          :card-presets="cardPresets"
          @update:model-value="onPlan(g.id, $event)"
        />
        <div v-if="instancesFor(g.mediaType).length || plexMember(g.id)" class="ob-sub-head">Rules</div>
        <div v-if="instancesFor(g.mediaType).length" class="ob-key-row">
          <label class="ob-label">{{ g.mediaType === 'tv' ? 'Sonarr' : 'Radarr' }}</label>
          <select v-model="local[g.id]!.link" class="ob-input">
            <option value="">None</option>
            <option v-for="i in instancesFor(g.mediaType)" :key="i.id" :value="i.id">{{ i.name || i.url }}</option>
          </select>
        </div>
        <PosterModeRules
          :group-id="g.id"
          :rules="local[g.id]!.rules"
          :available-labels="local[g.id]!.labels"
          :has-plex="!!plexMember(g.id)"
          :arr-label="g.mediaType === 'tv' ? 'Sonarr' : 'Radarr'"
          :arr-instance-id="local[g.id]!.link || null"
          @update:rules="local[g.id]!.rules = $event"
        />
      </template>
    </div>
  </div>
</template>

<style scoped src="./onboardingForm.css"></style>
<style scoped>
select.ob-input { appearance: auto; }
.ob-sub-head { margin: 10px 0 2px; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted, var(--text-secondary)); }
</style>
