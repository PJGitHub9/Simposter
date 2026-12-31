<template>
  <div class="group-card" :data-library="group.name || 'New group'">
    <!-- The group's own name, with a pencil button to edit it. It is mirrored
         into the Plex mapping's displayName through update:mapping. -->
    <div class="group-heading-row">
      <input
        v-if="editingName"
        ref="nameInputRef"
        v-model="nameDraft"
        type="text"
        placeholder="New Group"
        class="group-heading-input"
        @blur="stopEditingName"
        @keydown.enter="($event.target as HTMLInputElement).blur()"
      />
      <template v-else>
        <h4 class="group-heading">{{ group.name || 'New group' }}</h4>
        <button type="button" class="icon-btn" title="Rename" @click="startEditingName">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
          </svg>
        </button>
      </template>
      <span v-if="anyDirty" class="unsaved-dot" title="Not saved yet">● Unsaved</span>
      <div class="library-actions" data-setting="Scan or remove this library" data-help="Scan this group now, or remove it from Simposter">
        <!-- One scan at a time, server-wide. A group with a main-Plex library scans
             through the parent (Plex and its linked libraries), others directly. -->
        <button
          v-if="hasAnyMember"
          @click="plexMember ? emit('scan-plex') : scanNonPlex()"
          :disabled="scanCooldown || anyScanRunning"
          class="scan-btn"
          :title="anyScanRunning && !thisGroupScanning ? 'Another scan is running' : `Scan ${group.name || 'this group'}`"
        >
          {{ thisGroupScanning ? 'Scanning...' : 'Scan' }}
        </button>
        <button @click="removeGroup" class="remove-btn">Remove group</button>
      </div>
    </div>
    <p v-if="scanError" class="scan-error">{{ scanError }}</p>
    <p v-if="warnings.length" class="group-summary-text"><span v-for="w in warnings" :key="w" class="summary-warn">{{ w }}</span></p>

    <p v-if="designSaved && !anyDirty" class="design-saved" role="status">
      New titles use {{ designPresetName }}. The posters you already have stay until you send them again.
      <router-link :to="updateLink">Preview and send them all</router-link>
      <UiButton size="sm" variant="ghost" @click="designSaved = false">Not now</UiButton>
    </p>

    <!-- New, or something is missing: the steps, with what is done. -->
    <ol v-if="!groupSaved || missing" class="gc-todo" aria-label="Steps for this group">
      <li v-for="(s, i) in steps" :key="s.name" :class="s.state">
        <button type="button" @click="goStep(i)">
          <span class="gc-mark" aria-hidden="true">{{ s.state === 'done' ? '✓' : i + 1 }}</span>
          <span><b>{{ s.name }}</b><em v-if="s.required">Required</em><small>{{ s.text }}</small></span>
        </button>
      </li>
    </ol>

    <div class="gc-flow">
    <div ref="stepsRef" class="gc-steps">
    <SettingsCard title="1. Libraries" description="The same library on each of your servers. A title gets the same art on all of them." :unsaved="secDirty['lp-linked']">
      <div data-setting="Linked libraries" data-help="Link or unlink a Plex, Jellyfin, Emby or Silo library">
          <div class="linked-card">
            <div v-for="row in serverRows" :key="row.type" class="server-row">
              <span class="server-type-badge" :class="row.type">{{ row.label }}</span>
              <div class="server-row-body">
                <div v-if="row.members.length" class="linked-member-list">
                  <span
                    v-for="m in row.members"
                    :key="`${m.serverId}:${m.libraryId}`"
                    class="linked-member-chip"
                    :class="{ 'chip-broken': !memberAvailable(m) }"
                    :title="!memberAvailable(m) ? `This server (${m.serverId}) isn't configured or is disabled -- unlink it, or re-enable the server in Connections.` : undefined"
                  >
                    {{ serverDisplayLabel(m.serverId) }}: {{ memberLibraryName(m) }}
                    <span v-if="!memberAvailable(m)" class="chip-warning">⚠ not configured</span>
                    <button type="button" class="chip-remove" title="Unlink" @click="unlinkMember(m)">✕</button>
                  </span>
                </div>
                <select v-if="row.options.length" class="linked-add-select" :aria-label="`Add a ${row.label} library`" @change="addPicked">
                  <option value="">+ Add a library</option>
                  <option v-for="o in row.options" :key="o.key" :value="o.key" :disabled="!!o.usedIn">{{ o.text }}</option>
                </select>
                <span v-else-if="!row.members.length" class="server-row-empty">No {{ isTv ? 'TV' : 'movie' }} libraries found</span>
              </div>
            </div>

            <p v-if="siloSharedNote" class="link-hint silo-shared-hint">{{ siloSharedNote }}</p>
            <p v-if="!serverRows.length" class="no-labels-hint">
              No media server yet. Add one in <router-link to="/settings?tab=media-servers">Connections</router-link>.
            </p>
          </div>
      </div>
    </SettingsCard>

      <SettingsCard :title="`2. ${arrLabel}`" :description="`The ${arrLabel} that adds ${isTv ? 'shows' : 'movies'} to this group. It tells Simposter about new ones, and tag rules read its tags.`" :unsaved="secDirty['lp-arr']">
        <SettingsRow v-if="arrChoices.length" :label="`Assigned ${arrLabel}`" group :help="arrHookText">
          <select :value="arrLinkedId || ARR_NONE" :aria-label="`${arrLabel} of this group`" @change="setArr(($event.target as HTMLSelectElement).value)">
            <option v-for="i in arrChoices" :key="i.id" :value="i.id">{{ arrOption(i) }}</option>
            <option :value="ARR_NONE">None</option>
          </select>
          <UiButton v-if="arrLinked" size="sm" @click="editArr">Open</UiButton>
        </SettingsRow>
        <SettingsRow v-else :label="`${arrLabel} webhook`" group :help="`No ${arrLabel} connected. New titles are found by library scans.`">
          <UiButton size="sm" @click="editArr">Add a {{ arrLabel }}</UiButton>
        </SettingsRow>
        <GroupWebhook v-if="arrLinked && arrHook === false && !arrUnsaved" :key="arrLinked.id" :arr-id="arrLinked.id" :app="arrLinked.name || arrLabel" :group-id="group.id" @added="loadArrHook" />
        <SettingsRow label="Check for new titles when a library scan runs"
          help="For new titles that no webhook reports, or as a backup if a webhook is missed.">
          <template #default="{ id }"><input :id="id" type="checkbox" role="switch" :checked="plan.scan" @change="onArtPlan({ ...plan, scan: ($event.target as HTMLInputElement).checked })" /></template>
        </SettingsRow>
      </SettingsCard>

      <SettingsCard title="3. Artwork" :description="`What every title gets: poster, ${isTv ? 'season posters, title cards, ' : ''}backdrop${hasThumb ? ' and thumb art' : ''}. Auto-send makes it for new titles by itself.`" :unsaved="secDirty['lp-art']">
        <template #actions><UiButton size="sm" @click="showArtGuide = true">Walk me through it</UiButton></template>
        <div data-setting="Library default poster plan" data-help="From, Overlays and If missing: MediUX, Simposter design or the server's poster">
          <ArtPlanEditor
            part="poster"
            :model-value="plan"
            :is-tv="isTv"
            :poster-presets="allPresets"
            :thumb-presets="thumbPresets"
            :card-presets="cardPresets"
            :backdrop-presets="backdropPresets"
            :has-thumb="hasThumb"
            @update:model-value="onArtPlan"
          />
        </div>
        <div class="other-art" data-setting="Other art" data-help="Season posters, backdrop, thumb art, title cards, MediUX pieces from one creator">
          <ArtPlanEditor
            part="other"
            :model-value="plan"
            :is-tv="isTv"
            :poster-presets="allPresets"
            :thumb-presets="thumbPresets"
            :card-presets="cardPresets"
            :backdrop-presets="backdropPresets"
            :has-thumb="hasThumb"
            @update:model-value="onArtPlan"
          />
        </div>
        <LibraryArtGuide
          v-if="showArtGuide"
          :model-value="plan"
          :is-tv="isTv"
          :library-name="group.name"
          :poster-presets="allPresets"
          :thumb-presets="thumbPresets"
          :card-presets="cardPresets"
          :backdrop-presets="backdropPresets"
          :has-thumb="hasThumb"
          :rule-count="ruleCount"
          @close="showArtGuide = false"
          @apply="(p: ArtPlan) => { onArtPlan(p); showArtGuide = false }"
        />
      </SettingsCard>

      <SettingsCard title="4. Tag rules" :description="`Exceptions: give titles with a ${plexMember ? 'Plex label or ' : ''}${arrLabel} tag a different plan.`" :unsaved="secDirty['lp-rules']">
        <div data-setting="Tag rules" :data-help="`A Plex label or a ${arrLabel} tag gives a title a different plan`">
          <PosterModeRules
            hide-order
            :group-id="group.id"
            :rules="group.posterModeRules || []"
            :available-labels="availableLabels"
            :has-plex="!!plexMember"
            :arr-label="arrLabel"
            :arr-instance-id="arrLinkedId"
            :can-rule="!!(plexMember || arrLinkedId)"
            :presets="allPresets"
            :is-tv="isTv"
            :thumb-presets="thumbPresets"
            :card-presets="cardPresets"
            :design-preset-name="designPresetName"
            :design-id="posterIds.design"
            :overlay-id="posterIds.overlay"
            :missing-choice="posterIds.missing"
            :no-thumb="!hasThumb"
            :library-defaults="libraryDefaults"
            @update:rules="onRulesChange"
          />
          <p v-if="!(plexMember || arrLinkedId) && !(group.posterModeRules || []).length" class="help-text">{{ plexConfigured ? 'Link a Plex library, or add' : 'Add' }} a {{ arrLabel }} in Settings → Connections, to add rules.</p>
        </div>
      </SettingsCard>

      <slot name="labels" />

      <SettingsCard v-if="hasAnyMember" title="Kept up to date" description="Jobs for this library. Each opens on its own page.">
        <div v-if="!groupSaved" class="help-text">Save this group first, then set these up.</div>
        <div v-else class="group-status" data-setting="Overlay check and Media Mirror" data-help="Redraw overlays when they change, and copy artwork from one server to the others">
          <div class="group-status-row">
            <span class="group-status-main"><span class="group-status-name">Overlay check</span>
              <span class="group-status-text">Redraws posters when a rating, resolution or list changes. {{ refreshSummary }}.</span></span>
            <router-link :to="pageLink('overlay-refresh')" class="group-status-link">{{ status?.overlayRefresh?.enabled ? 'Change' : 'Set up' }}<span class="sr-only"> Overlay check</span></router-link>
          </div>
          <div class="group-status-row">
            <span class="group-status-main"><span class="group-status-name">Media Mirror</span>
              <span class="group-status-text">Copies artwork from one server to the others. {{ hasMultipleMembers ? `${mirrorSummary}.` : 'Needs this library on a second server.' }}</span></span>
            <router-link v-if="hasMultipleMembers" :to="pageLink('media-mirror')" class="group-status-link">{{ status?.mirror?.enabled ? 'Change' : 'Set up' }}<span class="sr-only"> Media Mirror</span></router-link>
          </div>
        </div>
      </SettingsCard>

      <details class="fold" data-setting="Library advanced settings" data-help="If a poster changes on the server, show a title on several servers as one card">
        <summary>
          <span class="fold-name">Advanced</span>
          <span class="fold-what">Server changes and merging</span>
          <span v-if="advChanged" class="fold-status on">Advanced · changed</span>
        </summary>
        <div class="fold-body">
          <div class="auto-send-section">
            <label class="auto-send-thumb on-change-field">
              <span class="label-text">If a poster changes on the server</span>
              <select :value="group.onServerChange || ''" @change="setGroupField('onServerChange', ($event.target as HTMLSelectElement).value || null)">
                <option value="">Same as in History, Changed on server</option>
                <option value="list">Leave it, list it in History</option>
                <option value="notify">Leave it and tell me</option>
                <option value="resend">Put Simposter's poster back</option>
                <option value="off">Don't check</option>
              </select>
            </label>
            <span class="help-text">When a scan finds art changed by someone else, like Kometa or a manual edit. A title's own Poster plan wins.</span>
          </div>
          <div v-if="hasMultipleMembers" class="merge-toggle-section">
            <label class="checkbox-label">
              <input type="checkbox" :checked="mergeEnabled" @change="onMergeToggle" />
              <span>Show a title found on more than one server as one card</span>
              <span v-if="mergeUnsaved" class="unsaved-dot" title="Not saved yet">● Unsaved</span>
            </label>
            <span class="help-text">On by default. Off shows each server's copy as its own card in the Movies and TV grids.</span>
          </div>
        </div>
      </details>
    </div>

    <aside v-if="hasAnyMember" class="gc-result">
      <SettingsCard title="What titles end up with" description="With the settings on this page.">
        <div data-setting="The library map" data-help="What each kind of title gets, piece by piece, from the library's artwork and the tag rules">
          <LibraryMap
            :group="group"
            :plan="plan"
            :rules="group.posterModeRules || []"
            :is-tv="isTv"
            :poster-presets="allPresets"
            :thumb-presets="thumbPresets"
            :card-presets="cardPresets"
            :counts="ruleMatchCounts[group.id] || []"
            :arrives="arrives"
          />
        </div>
      </SettingsCard>
    </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { extraArtFor } from '@/services/thumbTargets'
// Replaces LinkedServerLibraries.vue + StandaloneServerLibraries.vue with one
// unified card -- a LibraryGroup is just a LibraryGroup now, regardless of
// whether it happens to have a Plex member, matching the user's own direct
// feedback: "there shouldnt be a jellyfin/emby only... if i only had
// jellyfin libraries, then in the groups, id have groups with only 1
// jellyfin library per group." Plex is no longer structurally special in
// this component -- it's just one more row that can be linked or not -- the
// one thing that's still genuinely different about it is the SEPARATE
// plex.libraryMappings/tvShowLibraryMappings array LibrariesTab.vue still
// has to keep in sync, since backend automation (auto_generate.py,
// webhooks.py, scheduler.py) reads that array directly, not LibraryGroup
// (CLAUDE.md's own documented, deliberate scope limit -- rewiring those
// consumers to LibraryGroup directly is real, separate, larger work).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { isSiloServer, siloGroupNames, siloSharedImageNote } from '@/services/siloGroups'
import { useSettingsStore, type LibraryGroup, type LibraryGroupMember, type ArrInstance, type PosterModeRule, type RulePosterMode, type ArtPlan } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { ARR_NONE, arrDisplayName, checkArrWebhook, fittingArrId, libraryArrId } from '@/services/arrWebhook'
import PosterModeRules from './PosterModeRules.vue'
import ArtPlanEditor from './ArtPlanEditor.vue'
import SettingsCard from './SettingsCard.vue'
import SettingsRow from './SettingsRow.vue'
import GroupWebhook from './GroupWebhook.vue'
import UiButton from '@/components/ui/UiButton.vue'
import LibraryArtGuide from './LibraryArtGuide.vue'
import LibraryMap from './LibraryMap.vue'
import { defaultArtPlan, groupDesign } from '@/services/artPlanEdit'
import { groupMissing, posterCell } from '@/services/groupSetup'
import { buildMap } from '@/services/libraryMap'
import { loadThumbPresets, loadCardPresets, loadBackdropPresets } from '@/services/thumbPresets'
import { MODE_LABELS, ruleMatchCounts } from '@/services/posterModes'

interface GroupStatus {
  mirror: {
    enabled: boolean
    sourceServerId: string | null
    targetServerIds: string[]
    scheduleEnabled: boolean
    lastRunAt: string | null
    nextRun: string | null
  }
  overlayRefresh: {
    enabled: boolean
    scheduleCron: string
    lastRunAt: string | null
    nextRun: string | null
  }
}
import { getApiBase } from '@/services/apiBase'
import { useScanStore } from '@/stores/scan'
import { confirmDialog } from '@/composables/useConfirm'

interface DiscoveredLibrary {
  serverId: string
  serverType: string
  libraryId: string
  libraryName: string
  mediaType: string
}
interface PlexLibraryOption {
  title: string
  key: string
  type: string
}
interface LibraryMapping {
  id: string
  title?: string
  displayName?: string
  autoGenerateEnabled?: boolean
  autoGeneratePresetId?: string | null
  autoGenerateTemplateId?: string | null
}
interface Preset {
  id: string
  name: string
}

const props = defineProps<{
  group: LibraryGroup
  mediaType: 'movie' | 'tv'
  discovered: DiscoveredLibrary[]
  plexLibraries: PlexLibraryOption[]
  usedPlexLibraryIds: Set<string>
  allPresets: Preset[]
  // The corresponding plex.libraryMappings[i]/tvShowLibraryMappings[i] entry
  // IF this group currently has a plex-1 member, else undefined.
  mapping?: LibraryMapping
  savedLibraryIds: Set<string>
  availableLabels: string[]
  scanCooldown: boolean
  scanningLibraryId: string | null
  // This group's own last-SAVED shape (from the backend), or null for a
  // brand-new not-yet-saved group. Used only to show a small "unsaved" dot
  // on specific fields (currently just "Merge items") -- the live `group`
  // prop above is always the current, possibly-unsaved, editable value.
  initialGroup?: LibraryGroup | null
  // Media Mirror / Overlay check status from /api/media-server/library-groups/status.
  status?: GroupStatus | null
  // This group's page is showing.
  open?: boolean
  // The step to start at, when a row of its card was clicked.
  step?: number
}>()

// Status line helpers (Media Mirror / Overlay check).
const groupSaved = computed(() => !!props.initialGroup)

// pr-116 edits: this group's own unsaved changes, section by section, so the
// pop-out shows what changed (the page's yellow outline sits behind it) and
// closing asks to save. Compared with the last saved copy of the group; a
// group the page has no saved copy of yet is compared with how it looked
// when the pop-out opened.
// A group with no saved copy yet is compared with how it looked when shown.
const openedAs = ref<LibraryGroup | null>(JSON.parse(JSON.stringify(props.group)))
const baselineGroup = computed<LibraryGroup | null>(() => (props.initialGroup as LibraryGroup | null) || openedAs.value)
// Key order and null-vs-missing don't count as changes.
function norm(v: unknown): string {
  const walk = (x: any): any => {
    if (Array.isArray(x)) return x.map(walk)
    if (x && typeof x === 'object') {
      const out: Record<string, any> = {}
      for (const k of Object.keys(x).sort()) if (x[k] !== null && x[k] !== undefined) out[k] = walk(x[k])
      return out
    }
    return x
  }
  return JSON.stringify(walk(v ?? null))
}
const SECTION_FIELDS: Record<string, (keyof LibraryGroup)[]> = {
  'lp-linked': ['name', 'members', 'mergeItems'],
  'lp-art': ['artPlan', 'posterModeDefault'],
  'lp-arr': ['arrInstanceId'],
  'lp-rules': ['posterModeRules'],
  'lp-server': ['onServerChange'],
}
const groupSecDirty = computed<Record<string, boolean>>(() => {
  const base = baselineGroup.value as any
  const cur = props.group as any
  const out: Record<string, boolean> = {}
  if (!base) return out
  for (const [sec, fields] of Object.entries(SECTION_FIELDS)) {
    out[sec] = fields.some(f => {
      // Merge items is on unless set off.
      if (f === 'mergeItems') return (cur.mergeItems !== false) !== (base.mergeItems !== false)
      // The plan a group with no plan shows is the default one.
      if (f === 'artPlan') return norm(cur.artPlan || defaultArtPlan()) !== norm(base.artPlan || defaultArtPlan())
      return norm(cur[f]) !== norm(base[f])
    })
  }
  return out
})
const secDirty = groupSecDirty
const anyDirty = computed(() => Object.values(secDirty.value).some(Boolean))
const ruleCount = computed(() => (props.group.posterModeRules || []).length)
const advChanged = computed(() => !!props.group.onServerChange || props.group.mergeItems === false)

// Only what is wrong; the steps say the rest.
const warnings = computed(() => {
  const out: string[] = []
  if (props.group.members.some(m => !memberAvailable(m))) out.push('A linked server is missing or disabled')
  // The steps at the top already say to pick one.
  if (missing.value) return out
  const preset = props.allPresets.some(p => p.id === presetValue.value)
  if (autoGenEnabled.value && !preset) out.push('Auto-send is on, but no design is set (step 3)')
  // v1.9.165: a webhook draws with the design preset too.
  else if (!autoGenEnabled.value && needsWebhookPreset.value) out.push(`No design for its ${arrLabel.value} webhook (step 3)`)
  return out
})

const whenText = (iso: string | null): string => {
  if (!iso) return ''
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return ''
  const mins = Math.round((Date.now() - t) / 60000)
  const ago = Math.abs(mins)
  const span = ago < 60 ? `${ago} min` : ago < 48 * 60 ? `${Math.round(ago / 60)} h` : `${Math.round(ago / 1440)} days`
  return mins >= 0 ? `${span} ago` : `in ${span}`
}

// v2.2.0-beta.12: thumb art choices only when a server here takes it.
const hasThumb = computed(() => extraArtFor(props.group.members.map(m => m.serverId), settingsStore.mediaServers.value).thumbArt)
const serverName = (id: string | null) => (id ? mediaServerLabel(id, settingsStore.mediaServers.value) : '?')

const mirrorSummary = computed(() => {
  const m = props.status?.mirror
  if (!m || !m.enabled) return 'Off'
  const parts = [`${serverName(m.sourceServerId)} → ${m.targetServerIds.map(serverName).join(', ') || '?'}`]
  parts.push(m.scheduleEnabled ? (m.nextRun ? `next run ${whenText(m.nextRun)}` : 'scheduled') : 'manual runs only')
  if (m.lastRunAt) parts.push(`last run ${whenText(m.lastRunAt)}`)
  return parts.join(' · ')
})

const refreshSummary = computed(() => {
  const r = props.status?.overlayRefresh
  if (!r || !r.enabled) return r?.lastRunAt ? `No schedule · last run ${whenText(r.lastRunAt)}` : 'No schedule'
  const parts = [r.nextRun ? `next run ${whenText(r.nextRun)}` : 'scheduled']
  if (r.lastRunAt) parts.push(`last run ${whenText(r.lastRunAt)}`)
  return parts.join(' · ')
})

// Same library/server pair the sidebar uses for this group's pages: the
// Plex library when the group has one, else its first library + server.
const pageLink = (page: 'media-mirror' | 'overlay-refresh') => {
  const name = props.mediaType === 'tv' ? `tv-${page}` : page
  const plex = props.group.members.find(m => m.serverId === 'plex-1')
  const first = props.group.members[0]
  const query: Record<string, string> = plex
    ? { library: plex.libraryId }
    : first ? { library: first.libraryId, server: first.serverId } : {}
  return { name, query }
}

const emit = defineEmits<{
  // Parent creates the corresponding mapping-array entry.
  'link-plex': [key: string, title: string]
  // Parent confirms (if already saved), splices the mapping entry, strips the
  // plex-1 member, and deletes the group entirely if it's now empty.
  'unlink-plex': []
  'update:mapping': [patch: Partial<LibraryMapping>]
  'scan-plex': []
  // Only emitted when a Plex member exists -- parent confirms (if saved),
  // splices the mapping entry, then deletes the whole group. A Plex-less
  // group's removal is handled entirely inside this component instead
  // (no mapping-array entry to coordinate).
  'remove-group': []
}>()

const settingsStore = useSettingsStore()
const groups = settingsStore.libraryGroups
// Silo shares one image per title across its libraries; say so when this
// group's Silo library isn't the only one in a group.
const siloSharedNote = computed(() => {
  const servers = settingsStore.mediaServers.value
  if (!props.group.members.some(m => isSiloServer(m.serverId, servers))) return ''
  const names = siloGroupNames(groups.value, servers, props.group.mediaType)
  return names.length > 1 ? siloSharedImageNote(names.join(', ')) : ''
})
const apiBase = getApiBase()
const scan = useScanStore()

function serverTypeFor(serverId: string): string {
  const s = settingsStore.mediaServers.value.find(s => s.id === serverId)
  return s?.type || serverId.split('-')[0] || 'plex'
}
function serverDisplayLabel(serverId: string): string {
  return mediaServerLabel(serverId, settingsStore.mediaServers.value)
}
function serverExists(serverId: string): boolean {
  return settingsStore.mediaServers.value.some(s => s.id === serverId)
}

// Plex is in use (URL + token, and its main server isn't switched off).
const plexConfigured = computed(() => settingsStore.plexActive.value)
const plexMember = computed<LibraryGroupMember | undefined>(() =>
  props.group.members.find(m => m.serverId === 'plex-1')
)

// One row per server type. A row shows when a server of that type is in use
// (so a library CAN be linked) or the group already has a member of that type
// (so an orphaned link stays visible and can be unlinked).
const serverRowDefs = [
  { type: 'plex', label: 'Plex' },
  { type: 'jellyfin', label: 'Jellyfin' },
  { type: 'emby', label: 'Emby' },
  { type: 'silo', label: 'Silo' },
] as const
const serverRows = computed(() =>
  serverRowDefs
    .map(d => ({ ...d, members: props.group.members.filter(m => serverTypeFor(m.serverId) === d.type), options: optionsFor(d.type) }))
    .filter(d =>
      d.members.length > 0 ||
      (d.type === 'plex' && plexConfigured.value) ||
      settingsStore.mediaServers.value.some(s => s.type === d.type && s.id !== 'plex-1' && s.enabled !== false)
    )
)

function memberAvailable(m: LibraryGroupMember): boolean {
  return m.serverId === 'plex-1' ? plexConfigured.value : serverExists(m.serverId)
}
function memberLibraryName(m: LibraryGroupMember): string {
  if (m.serverId === 'plex-1') {
    const opt = props.plexLibraries.find(p => p.key === m.libraryId)
    if (opt) return opt.title
  }
  return m.libraryName || m.libraryId
}
function unlinkMember(m: LibraryGroupMember) {
  // The main Plex server's library also has a library-mapping entry the parent
  // owns (auto-generate settings etc.), so its unlink goes through the parent.
  if (m.serverId === 'plex-1') emit('unlink-plex')
  else removeMember(m)
}

// A group not saved yet starts with the Radarr/Sonarr that fits it (4K with 4K).
const withArr = (g: LibraryGroup): LibraryGroup => props.initialGroup || g.arrInstanceId ? g
  : { ...g, arrInstanceId: fittingArrId(g, settingsStore.arrInstances.value) || null }

function linkPlex(key: string) {
  const opt = props.plexLibraries.find(p => p.key === key)
  if (!opt) return
  groups.value = groups.value.map(g =>
    g.id === props.group.id
      ? withArr({ ...g, name: g.name || opt.title, members: [...g.members, { serverId: 'plex-1', libraryId: opt.key, libraryName: opt.title }] })
      : g
  )
  emit('link-plex', opt.key, opt.title)
}

// Each server's libraries of this kind that aren't in this group. One that is in
// another group is shown greyed out with that group's name. A group holds at
// most one library from the main Plex server.
type PickerOption = { key: string; text: string; usedIn: string }
function optionsFor(type: string): PickerOption[] {
  const owner = new Map<string, string>()
  for (const g of groups.value) for (const m of g.members) owner.set(`${m.serverId}:${m.libraryId}`, g.id === props.group.id ? '' : g.name || 'New group')
  const all = [
    ...(plexConfigured.value && !plexMember.value
      ? props.plexLibraries.filter(p => p.type === (props.mediaType === 'movie' ? 'movie' : 'show'))
        .map(p => ({ serverId: 'plex-1', libraryId: p.key, libraryName: p.title })) : []),
    ...props.discovered.filter(d => d.mediaType === props.mediaType && d.serverId !== 'plex-1'),
  ].filter(o => serverTypeFor(o.serverId) === type)
  const several = new Set(all.map(o => o.serverId)).size > 1
  return all.map(o => {
    const key = `${o.serverId}:${o.libraryId}`
    const usedIn = owner.get(key) || (o.serverId === 'plex-1' && props.usedPlexLibraryIds.has(o.libraryId) ? 'another group' : '')
    return { key, own: owner.get(key) === '', usedIn, text: `${several ? `${serverDisplayLabel(o.serverId)}: ` : ''}${o.libraryName}${usedIn ? ` (in ${usedIn})` : ''}` }
  }).filter(o => !o.own).sort((a, b) => Number(!!a.usedIn) - Number(!!b.usedIn))
}

function addPicked(e: Event) {
  const select = e.target as HTMLSelectElement
  const key = select.value
  select.value = ''
  if (!key) return
  const sep = key.indexOf(':')
  const serverId = key.slice(0, sep)
  const libraryId = key.slice(sep + 1)
  if (serverId === 'plex-1') {
    linkPlex(libraryId)
    return
  }
  const lib = props.discovered.find(d => d.serverId === serverId && d.libraryId === libraryId)
  if (!lib) return
  groups.value = groups.value.map(g =>
    g.id === props.group.id
      ? withArr({ ...g, name: g.name || lib.libraryName, members: [...g.members, { serverId: lib.serverId, libraryId: lib.libraryId, libraryName: lib.libraryName }] })
      : g
  )
}

function removeMember(member: LibraryGroupMember) {
  groups.value = groups.value.map(g =>
    g.id === props.group.id
      ? { ...g, members: g.members.filter(m => !(m.serverId === member.serverId && m.libraryId === member.libraryId)) }
      : g
  )
}

const nameDraft = ref(props.group.name)
watch(() => props.group.name, v => { if (!editingName.value) nameDraft.value = v })
const editingName = ref(false)
const nameInputRef = ref<HTMLInputElement | null>(null)
function startEditingName() {
  nameDraft.value = props.group.name
  editingName.value = true
  nextTick(() => nameInputRef.value?.focus())
}
function stopEditingName() {
  if (nameDraft.value !== props.group.name) {
    groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, name: nameDraft.value } : g)
    if (plexMember.value) emit('update:mapping', { displayName: nameDraft.value })
  }
  editingName.value = false
}

const hasAnyMember = computed(() => props.group.members.length > 0)
const hasMultipleMembers = computed(() => props.group.members.length > 1)
const mergeEnabled = computed(() => props.group.mergeItems !== false)
// Staged like every other field on this card: the page-wide Save sends it
// (libraryGroups is in SettingsView's unsaved-changes diff, so the section
// turns yellow). The dot marks it against the last-saved group.
function onMergeToggle(e: Event) {
  const checked = (e.target as HTMLInputElement).checked
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, mergeItems: checked } : g)
}
// Radarr for a movie group, Sonarr for a TV group.
const arrType = computed(() => (props.group.mediaType === 'tv' ? 'sonarr' : 'radarr'))
const arrLabel = computed(() => (arrType.value === 'sonarr' ? 'Sonarr' : 'Radarr'))
// Every one of its kind (the line shows when there's any).
const arrChoices = computed(() => settingsStore.arrInstances.value.filter(i => i.type === arrType.value))
// The one Radarr/Sonarr this library uses (v1.9.145): its link while that one
// exists, else the first enabled one, as its webhook does; none when unticked
// on every card (v1.9.156).
const arrLinkedId = computed(() => libraryArrId(props.group, settingsStore.arrInstances.value) || null)
const arrLinked = computed(() => arrChoices.value.find(i => i.id === arrLinkedId.value) || null)
// Simposter makes this library's posters, a Radarr/Sonarr sends its new
// titles, and there's no design preset to draw them with (v1.9.165).
const needsWebhookPreset = computed(() => !!arrLinked.value && !props.group.posterModeDefault
  && props.group.autoSendPoster !== false && !presetValue.value)
// The address only where two share a name.
const arrOption = (i: ArrInstance) => (i.name && arrChoices.value.filter(x => x.name === i.name).length === 1
  ? `${i.name}${i.enabled === false ? ', switched off' : ''}` : arrDisplayName(i))
function setArr(id: string) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, arrInstanceId: id } : g)
}
// Is this group's webhook in its Radarr/Sonarr? null: not known (or not saved yet).
const arrHook = ref<boolean | null>(null)
const arrUnsaved = computed(() => !!secDirty.value['lp-arr'] || !groupSaved.value)
async function loadArrHook() {
  arrHook.value = null
  const id = arrLinkedId.value
  if (!props.open || !id || arrUnsaved.value) return
  const st = await checkArrWebhook(id, [props.group.id])
  if (id === arrLinkedId.value) arrHook.value = st?.libraries?.find(l => l.id === props.group.id)?.has_hook ?? null
}
watch([() => props.open, arrLinkedId, arrUnsaved], loadArrHook, { immediate: true })
onMounted(() => window.addEventListener('simposter-arr-webhooks-synced', loadArrHook))
onBeforeUnmount(() => window.removeEventListener('simposter-arr-webhooks-synced', loadArrHook))
const arrHookText = computed(() => !arrLinked.value ? 'Nothing tells Simposter about new titles, except library scans.'
  : arrUnsaved.value ? 'Save to use it.'
  : arrHook.value ? 'Its webhook is set up: new titles are handled right away.'
  : arrHook.value === false ? 'It has no webhook for this group yet, so new titles wait for a scan.'
  : '')
// How new titles get here, as things are set up now.
const arrives = computed(() => {
  const app = arrLinked.value?.name || arrLabel.value
  const hook = !!arrLinked.value && !arrUnsaved.value && arrHook.value !== false
  const sends = settingsStore.automation.value.webhookAutoSend !== false
  if (hook && arrHook.value === null) return ''
  if (hook && sends) return `Sent by itself when ${app} adds a new title${plan.value.scan ? ', and when a library scan finds one' : ''}.`
  if (hook) return `Made when ${app} adds a new title, but not sent: "Send webhook posters to your media servers" is off in Settings → New titles.${plan.value.scan ? ' Sent when a library scan finds a new title.' : ''}`
  if (plan.value.scan) return `Sent by itself when a library scan finds a new title. ${arrLinked.value ? `${app} has no webhook for this group${arrUnsaved.value ? ' until you save' : ''}` : `No ${arrLabel.value} is assigned`}, so not before.`
  return 'New titles get nothing by themselves yet: set up a webhook or turn on library scans in step 2.'
})
// The steps of a new group: what must be there, and what is.
const missing = computed(() => groupMissing(props.group, props.allPresets))
watch(() => [props.open, props.step] as const, ([open, step]) => { if (open && step) void nextTick(() => goStep(step - 1, 'auto')) }, { immediate: true })
const steps = computed(() => {
  const g = props.group
  const poster = posterCell(g, { posters: props.allPresets, cards: [], thumbs: [], backdrops: [] })
  const rules = ruleCount.value
  return [
    { name: 'Libraries', required: true, state: g.members.length ? 'done' : 'todo',
      text: g.members.map(m => `${serverDisplayLabel(m.serverId)}: ${memberLibraryName(m)}`).join(', ') || 'Add at least one' },
    { name: arrLabel.value, required: false, state: arrLinked.value ? 'done' : '',
      text: arrLinked.value?.name || (arrLinked.value ? arrLabel.value : 'None') },
    { name: 'Artwork', required: true, state: poster.missing ? 'todo' : 'done', text: poster.text },
    { name: 'Tag rules', required: false, state: rules ? 'done' : '', text: rules ? `${rules} rule${rules === 1 ? '' : 's'}` : 'None' },
  ]
})
const stepsRef = ref<HTMLElement | null>(null)
function goStep(i: number, behavior: ScrollBehavior = 'smooth') {
  stepsRef.value?.querySelectorAll('.sc')[i]?.scrollIntoView({ behavior, block: 'start' })
}
// Opens that Radarr/Sonarr's card, with its webhooks (changes here stay staged for Save).
const router = useRouter()
function editArr() {
  const id = arrLinked.value?.id || arrChoices.value[0]?.id || `new-${arrType.value}`
  void router.push({ query: { ...router.currentRoute.value.query, tab: 'media-servers', arr: id } })
}
// Poster mode rules are staged like the other group fields; the page-wide Save sends them.
function onRulesChange(rules: PosterModeRule[]) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, posterModeRules: rules } : g)
}
// Thumb art presets for the Automatic sends picker, fetched once per page load for every card.
const thumbPresets = ref<{ id: string; name?: string }[]>([])
loadThumbPresets().then(list => { thumbPresets.value = list })
// v1.9.161: backdrop presets for the artwork plan's Backdrop row.
const backdropPresets = ref<{ id: string; name?: string }[]>([])
loadBackdropPresets().then(list => { backdropPresets.value = list })
const cardPresets = ref<{ id: string; name?: string }[]>([])
loadCardPresets().then(list => { cardPresets.value = list })

const mergeUnsaved = computed(() => {
  if (!props.initialGroup) return false
  return mergeEnabled.value !== (props.initialGroup.mergeItems !== false)
})
const autoGenEnabled = computed(() =>
  plexMember.value ? !!props.mapping?.autoGenerateEnabled : !!props.group.autoGenerateEnabled
)
const presetValue = computed(() => {
  const tId = plexMember.value ? props.mapping?.autoGenerateTemplateId : props.group.autoGenerateTemplateId
  const pId = plexMember.value ? props.mapping?.autoGeneratePresetId : props.group.autoGeneratePresetId
  // A main-Plex group's value comes from LibrariesTab's localLibraries, whose
  // getter already hands back the combined "template:preset" form -- adding the
  // template again produced "template:template:preset", which matches no option,
  // so the dropdown went blank right after every pick.
  if (pId && pId.includes(':')) return pId
  if (tId && pId) return `${tId}:${pId}`
  return pId || ''
})
// The plan's poster choice is also the library's poster plan, so Save
// re-applies it to the titles when it changed (SettingsView's rule check).
// v1.9.113: a group added in this session has no plan until the server sends
// one back after Save, so the Artwork box was empty. Show the plan the server
// gives a group with no settings (art_plan.from_legacy); editing it sets
// artPlan, and leaving it alone saves exactly that.
const plan = computed<ArtPlan>(() => props.group.artPlan || defaultArtPlan())
// "Try a title": what each piece gets from the Library default (the library map's last row).
const libraryDefaults = computed(() => {
  const rows = buildMap(props.group, plan.value, [], isTv.value, props.allPresets, thumbPresets.value, cardPresets.value)
  const lib = rows[rows.length - 1]
  if (!lib) return {}
  return { poster: lib.poster.text, season: lib.season.text, backdrop: lib.backdrop.text, thumb: lib.thumb.text, titlecard: lib.cards.text }
})
function onArtPlan(next: ArtPlan) {
  const po = next.poster
  const mode = po.source === 'mediux' ? (po.overlays ? 'mediux_overlay' : 'mediux')
    : po.source === 'server' ? (po.overlays ? 'overlay_only' : 'leave_alone') : null
  setGroup({ artPlan: next, posterModeDefault: mode as RulePosterMode | null })
}
const isTv = computed(() => props.group.mediaType === 'tv')
const showArtGuide = ref(false)  // pr-116 edits: the Artwork walkthrough

// v1.9.107: the Library default's design preset (the Poster box's Preset), by name.
const designPresetName = computed(() => {
  const id = groupDesign(plan.value.poster).id
  return id ? props.allPresets.find(p => p.id === id)?.name || id.split(':').pop()! : ''
})
// What "Group default" stands for in a rule's lists, so it isn't offered twice.
const posterIds = computed(() => {
  const po = plan.value.poster
  const id = (t?: string | null, p?: string | null) => (p ? `${t || 'uniformlogo'}:${p}` : '')
  const design = groupDesign(po).id
  const waiting = id(po.waitingTemplateId || po.templateId, po.waitingPresetId || po.presetId)
  return { design, overlay: id(po.overlayTemplateId, po.overlayPresetId) || design,
    missing: po.waiting !== 'design' ? 'server' : waiting === design ? 'design' : waiting }
})
// A saved design change only reaches new titles: offer the ones already there.
const savedDesign = (g?: LibraryGroup | null) => {
  const po = g?.artPlan?.poster
  return po?.source === 'design' && po.presetId ? `${po.templateId || 'uniformlogo'}:${po.presetId}` : ''
}
const designSaved = ref(false)
watch(() => [props.initialGroup?.id, savedDesign(props.initialGroup)] as const, ([id, now], [oldId, before]) => {
  designSaved.value = id === oldId && !!before && !!now && now !== before
})
const updateLink = computed(() => {
  const m = plexMember.value || props.group.members[0]
  return { path: isTv.value ? '/tv-shows' : '/movies',
    query: { library: m?.libraryId || '', ...(m && m.serverId !== 'plex-1' ? { server: m.serverId } : {}), send: 'all' } }
})
function setGroupField(key: 'onServerChange', value: string | null) {
  setGroup({ [key]: value } as Partial<LibraryGroup>)
}
function setGroup(patch: Partial<LibraryGroup>) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, ...patch } : g)
}

// Plex-anchored groups delegate scanning to the parent (fires the existing
// scan-library emit, which SettingsView.vue's scanLibrary() already also
// runs scan-linked for afterward -- Quirk #66); a Plex-less group scans each
// of its own members directly (mirrors StandaloneServerLibraries.vue's
// original scanGroup()).
const scanningNonPlex = ref(false)
const scanError = ref('')
// Any scan anywhere (the shared status the progress popup follows), or this
// card's own scan between its per-library requests.
const anyScanRunning = computed(() => scan.running.value || scan.checking.value || scanningNonPlex.value)
const thisGroupScanning = computed(() =>
  plexMember.value ? props.scanningLibraryId === props.mapping?.id && !!props.mapping?.id : scanningNonPlex.value
)
async function scanNonPlex() {
  if (anyScanRunning.value) return
  scanningNonPlex.value = true
  scan.running.value = true
  scanError.value = ''
  // Connects this scan to the SAME global scan-progress overlay the Plex
  // scan already uses (App.vue's startScanPolling() is triggered by this
  // exact visible flip, matching SettingsView.vue's own scanLibrary()) --
  // previously a Plex-less group's "Scan" click had no visible feedback
  // anywhere outside this card's own small busy state, even though the
  // backend (as of this fix) now reports real per-library/per-phase
  // progress into scan_status the whole time.
  scan.visible.value = true
  scan.log.value = ['Starting scan...']
  scan.progress.value = { processed: 0, total: 0 }
  scan.current.value = ''
  try {
    for (const m of props.group.members) {
      // Each request returns once that library's scan has finished, so this
      // card knows when it's busy -- re-assert the shared flag per library in
      // case the progress poller saw the gap between two and cleared it.
      scan.running.value = true
      const params = new URLSearchParams({
        library_id: m.libraryId,
        media_type: props.mediaType,
        library_name: m.libraryName || m.libraryId,
      })
      const res = await fetch(`${apiBase}/api/media-server/${m.serverId}/scan?${params.toString()}`, { method: 'POST' })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data?.detail || `Scan failed (${res.status})`)
      }
    }
  } catch (e) {
    scanError.value = e instanceof Error ? e.message : 'Scan failed'
  } finally {
    // Every request has returned, so the scan is over either way.
    scan.running.value = false
    scanningNonPlex.value = false
  }
}

async function removeGroup() {
  if (plexMember.value) {
    emit('remove-group')
    return
  }
  const id = props.group.id
  const ok = await confirmDialog({
    title: 'Remove this group from Simposter?',
    message: 'Its cache/settings are dropped, but nothing is deleted from the media server itself.',
    confirmLabel: 'Remove',
    danger: true,
  })
  if (!ok) return
  groups.value = groups.value.filter(g => g.id !== id)
}
</script>

<style scoped>
/* The four steps, with the outcome beside them where there is room. */
.gc-flow { container-type: inline-size; }
.gc-steps { min-width: 0; }
.gc-todo { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--space-2); margin: 0 0 var(--space-4); padding: 0; list-style: none; }
.gc-todo button { display: flex; align-items: flex-start; gap: 10px; width: 100%; height: 100%; padding: var(--space-3); border: 1px solid var(--border); border-radius: var(--radius-md); background: none; color: var(--text-primary); font: inherit; font-size: var(--fs-body); text-align: left; cursor: pointer; }
.gc-todo button:hover { background: color-mix(in srgb, var(--text-primary) 4%, transparent); }
.gc-todo .todo button { border-color: color-mix(in srgb, var(--warning) 60%, transparent); }
.gc-todo b { font-weight: 600; }
.gc-todo em { margin-left: 8px; font-style: normal; font-size: var(--fs-caption); color: var(--text-tertiary); }
.gc-todo small { display: block; margin-top: 2px; font-size: var(--fs-small); color: var(--text-secondary); overflow-wrap: anywhere; }
.gc-todo .todo small { color: var(--warning); }
.gc-mark { flex: 0 0 22px; height: 22px; border-radius: 50%; border: 1px solid var(--border); display: grid; place-items: center; font-size: var(--fs-caption); color: var(--text-secondary); }
.gc-todo .done .gc-mark { border-color: transparent; background: color-mix(in srgb, var(--accent) 22%, transparent); color: var(--accent); }
@media (max-width: 900px) { .gc-todo { grid-template-columns: minmax(0, 1fr); } }
.other-art { margin-top: var(--space-4); }
.gc-flow > .gc-result { min-width: 0; margin-top: var(--space-4); }
@media (min-width: 1500px) {
  .gc-flow { container-type: normal; display: grid; grid-template-columns: minmax(0, 1fr) minmax(340px, 30%); gap: var(--space-4); align-items: start; }
  /* No library yet, so no outcome to show: the steps use the full width. */
  .gc-flow:not(:has(> .gc-result)) { grid-template-columns: minmax(0, 1fr); }
  .gc-flow > .gc-result { position: sticky; top: 12px; margin-top: 0; max-height: calc(100vh - 110px); overflow-y: auto; }
}
.gc-result :deep(.lm-grid) { grid-template-columns: minmax(0, 1fr); }
.group-heading-row .library-actions { margin: 0 0 0 auto; padding: 0; border: 0; }
.design-saved { display: flex; flex-wrap: wrap; gap: var(--space-1) var(--space-3); margin: 0 0 var(--space-4); padding: var(--space-3) var(--space-4); border: 1px solid color-mix(in srgb, var(--info) 45%, transparent); border-radius: var(--radius-md); font-size: var(--fs-small); color: var(--text-primary); }
.group-summary-text { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 0 0 var(--space-3); font-size: var(--fs-small); color: var(--text-secondary); }
.arr-link-name { font-size: var(--fs-small); }
.adv-fold { margin-top: 12px; }
/* v1.9.108: the pop-out editor */
/* pr-116 edits: this group's unsaved changes. */
:root[data-theme='light'] .lib-pop-note-warn,
:root[data-theme='light'] .lp-nav-unsaved,

.group-card {
  min-width: 0;
}
.group-card:last-of-type { margin-bottom: 0; }

.group-heading-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  min-height: 30px;
}
.group-heading { margin: 0; font-size: 1.25rem; font-weight: 600; color: var(--text-primary); }
.group-heading-input {
  display: block;
  width: 100%;
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text-primary);
  padding: 6px 8px;
  border: 1px solid var(--accent);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
}
.icon-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 4px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}
.icon-btn:hover { color: var(--accent); background: rgba(255, 255, 255, 0.06); }
.summary-warn { color: #ffb86b; }
.linked-card {
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.015);
  overflow: hidden;
}

.server-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}
.server-row:last-child { border-bottom: none; }
.server-row-body { flex: 1; min-width: 0; }
.server-row-empty {
  display: inline-block;
  padding: 6px 0;
  color: var(--text-muted);
  font-size: var(--fs-meta);
  font-style: italic;
}

.repoint-hint {
  margin: 6px 0 0 0;
  font-size: var(--fs-caption);
  color: var(--text-muted);
  font-style: italic;
}

.linked-member-list { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0; }
.linked-member-chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.03);
  font-size: var(--fs-small);
}
.linked-member-chip.chip-broken {
  border-color: rgba(240, 93, 123, 0.5);
  background: rgba(240, 93, 123, 0.08);
}
.chip-warning {
  color: #f05d7b;
  font-size: var(--fs-caption);
  font-weight: 600;
  white-space: nowrap;
}
.chip-remove {
  border: none;
  background: none;
  color: var(--text-secondary);
  cursor: pointer;
  padding: 0 2px;
  font-size: var(--fs-meta);
}
.chip-remove:hover { color: #f05d7b; }

.server-type-badge {
  display: inline-block;
  font-size: var(--fs-caption);
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  white-space: nowrap;
  background: rgba(255, 255, 255, 0.06);
  color: var(--text-primary);
}
.server-row .server-type-badge {
  flex-shrink: 0;
  width: 68px;
  text-align: center;
  margin-top: 4px;
}
.server-type-badge.plex { background: rgba(229, 160, 13, 0.15); color: #e5a00d; }
.server-type-badge.jellyfin { background: rgba(170, 92, 195, 0.15); color: #aa5cc3; }
.server-type-badge.emby { background: rgba(82, 181, 75, 0.15); color: #52b54b; }
.server-type-badge.silo { background: rgba(79, 143, 214, 0.15); color: #4f8fd6; }

.linked-add-select {
  width: 100%;
  max-width: 340px;
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-small);
}

.merge-toggle-section {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.merge-toggle-section .help-text { margin-left: 24px; margin-top: 4px; }

.arr-link {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.arr-link {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.arr-link-line {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.arr-link-name {
  font-size: var(--fs-small);
  color: var(--text-primary);
}

.auto-send-section { margin-top: 14px; padding-top: 14px; border-top: 1px solid rgba(255, 255, 255, 0.05); display: flex; flex-direction: column; gap: 8px; }
.auto-send-thumb { display: flex; flex-direction: column; gap: 4px; margin-left: 26px; max-width: 360px; }
.auto-send-thumb.on-change-field { margin-left: 0; }

.library-default { display: flex; flex-direction: column; gap: 8px; }
.library-default .label-text { margin-bottom: 0; }
.default-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; }
.default-grid label { display: flex; flex-direction: column; gap: 2px; }
.default-grid .help-text { margin-top: 0; }
.default-grid select { padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-small); }
.warn-text { color: #fbbf24; }
.design-row { display: flex; flex-direction: column; gap: 2px; max-width: 360px; }
.design-row .help-text { margin-top: 0; }
.design-row select { padding: 5px 8px; border: 1px solid var(--border); border-radius: 6px; background: rgba(255, 255, 255, 0.04); color: var(--text-primary); font-size: var(--fs-meta); }
.auto-gen-section {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.checkbox-label { display: flex; align-items: center; gap: 10px; cursor: pointer; }
.checkbox-label input[type="checkbox"] { width: auto; cursor: pointer; }
.checkbox-label span { font-weight: 500; color: var(--text-primary); font-size: var(--fs-small); }
.unsaved-dot { font-weight: 600 !important; color: #f0c040 !important; font-size: var(--fs-caption) !important; white-space: nowrap; }
.preset-selection { margin-top: 10px; margin-left: 24px; }
.preset-selection select {
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-small);
  width: 100%;
}
.label-text { display: block; font-weight: 500; color: var(--text-primary); font-size: var(--fs-small); margin-bottom: 4px; }
.help-text { display: block; font-size: var(--fs-caption); color: var(--text-muted); margin-top: 4px; line-height: 1.3; }

.plex-only-tag {
  display: inline-block;
  font-size: var(--fs-caption);
  font-weight: 600;
  padding: 1px 7px;
  border-radius: 5px;
  background: rgba(229, 160, 13, 0.12);
  color: #e5a00d;
  vertical-align: middle;
  margin-left: 4px;
}

.no-labels-hint {
  font-size: var(--fs-meta);
  color: var(--text-muted);
  font-style: italic;
  margin: 0;
  padding: 0 12px 10px;
}

.library-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.scan-btn {
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(61, 214, 183, 0.1);
  color: var(--accent);
  font-size: var(--fs-meta);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  white-space: nowrap;
}
.scan-btn:hover:not(:disabled) { background: rgba(61, 214, 183, 0.2); border-color: var(--accent); }
.scan-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.remove-btn {
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: rgba(255, 0, 0, 0.1);
  color: #ff6b6b;
  font-size: var(--fs-meta);
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}
.remove-btn:hover:not(:disabled) { background: rgba(255, 0, 0, 0.2); border-color: #ff6b6b; }

.scan-error {
  margin: 8px 0 0 0;
  font-size: var(--fs-caption);
  color: #f05d7b;
}

.link-hint {
  font-size: var(--fs-caption);
  color: var(--text-muted);
  margin: 0;
  padding: 0 12px 10px;
}
.silo-shared-hint { color: #e5a00d; }

.group-status { display: flex; flex-direction: column; }
.group-status-row { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-3) 0; }
.group-status-row + .group-status-row { border-top: 1px solid var(--border); }
.group-status-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.group-status-name { color: var(--text-primary); font-weight: 600; font-size: var(--fs-body); }
.group-status-text { color: var(--text-secondary); font-size: var(--fs-small); }
.group-status-link { flex: none; display: inline-flex; align-items: center; min-height: 32px; padding: 0 12px; border: 1px solid color-mix(in srgb, var(--text-primary) 18%, transparent); border-radius: var(--radius-md); background: var(--surface-soft); color: var(--text-primary); font-size: var(--fs-small); font-weight: 500; text-decoration: none; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.group-status-link:hover { border-color: var(--accent); }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .icon-btn:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .summary-warn { color: color-mix(in srgb, #ffb86b 55%, black); }
:root[data-theme='light'] .link-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .chip-warning { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .chip-remove:hover { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .server-type-badge.plex { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .server-type-badge.jellyfin { color: var(--text-secondary); }
:root[data-theme='light'] .server-type-badge.emby { color: var(--text-secondary); }
:root[data-theme='light'] .server-type-badge.silo { color: color-mix(in srgb, #4f8fd6 55%, black); }
:root[data-theme='light'] .unsaved-dot { color: color-mix(in srgb, #f0c040 55%, black) !important; }
:root[data-theme='light'] .plex-only-tag { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .scan-btn { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .remove-btn { color: color-mix(in srgb, #ff6b6b 55%, black); }
:root[data-theme='light'] .scan-error { color: color-mix(in srgb, #f05d7b 55%, black); }
:root[data-theme='light'] .silo-shared-hint { color: color-mix(in srgb, #e5a00d 55%, black); }

/* v1.9.109: the pop-out's numbered sections (same pieces as the Settings pages). */
</style>
