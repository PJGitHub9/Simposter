<template>
  <!-- v1.9.108: Edit opens the group in a pop-out window instead of growing
       the page; this placeholder keeps its place in the list meanwhile. -->
  <div v-if="expanded" class="group-card group-card-placeholder">
    <div class="group-heading-row">
      <h4 class="group-heading">{{ group.name || 'New Group' }}</h4>
      <span class="editing-chip">Editing</span>
      <span v-if="anyDirty" class="unsaved-dot" title="Not saved yet">● Unsaved</span>
      <button type="button" class="edit-toggle" @click="requestClose">Close</button>
    </div>
  </div>
  <Teleport to="body" :disabled="!expanded">
  <div :class="expanded ? 'lib-pop-overlay' : 'lib-pop-off'" @mousedown.self="requestClose">
  <div ref="popRef" class="group-card" :class="{ 'lib-pop': expanded, 'group-card-unsaved': anyDirty }" @scroll.passive="onPopScroll" :role="expanded ? 'dialog' : undefined"
       :aria-modal="expanded ? 'true' : undefined" :aria-label="expanded ? `Edit ${group.name || 'library group'}` : undefined">
    <!-- The group's own name -- a plain heading with a pencil button to edit it,
         not an always-editable textbox (matches this app's already-established
         group-heading pattern). Always lives on the LibraryGroup itself now,
         regardless of whether a Plex member is present -- if it is, this is
         mirrored into that mapping's own displayName via the update:mapping
         emit, so anything reading it there stays in sync. -->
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
        <h4 class="group-heading">{{ group.name || 'New Group' }}</h4>
        <button type="button" class="icon-btn" title="Rename" @click="startEditingName">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
          </svg>
        </button>
      </template>
      <span v-if="anyDirty && !expanded" class="unsaved-dot" title="Not saved yet">● Unsaved</span>
      <button type="button" class="edit-toggle" :aria-expanded="expanded" @click="expanded ? requestClose() : (expanded = true)">
        {{ expanded ? 'Done' : 'Edit' }}
      </button>
    </div>

    <!-- Collapsed: one summary line per group, so a page with several groups
         stays short. Edit opens every setting below. -->
    <div v-if="!expanded" class="group-summary">
      <div class="summary-servers">
        <span
          v-for="m in summaryMembers"
          :key="`${m.serverId}:${m.libraryId}`"
          class="summary-chip"
          :class="{ 'chip-broken': !memberAvailable(m) }"
        >
          <span class="summary-type" :class="serverTypeFor(m.serverId)">{{ serverTypeFor(m.serverId) }}</span>
          {{ memberLibraryName(m) }}
        </span>
        <span v-if="!group.members.length" class="summary-muted">No libraries linked yet</span>
      </div>
      <p class="summary-text">
        <span v-for="(part, i) in summaryParts" :key="i" :class="{ 'summary-warn': part.warn }">{{ part.text }}</span>
      </p>
    </div>

    <template v-if="expanded">
    <p class="lp-sub">
      <span>{{ isTv ? 'TV library' : 'Movie library' }}</span>
      <span v-for="m in summaryMembers" :key="`${m.serverId}:${m.libraryId}`">{{ serverDisplayLabel(m.serverId) }}: {{ memberLibraryName(m) }}</span>
      <span v-if="ruleCount" class="lp-sub-rules">{{ ruleCount }} rule{{ ruleCount === 1 ? '' : 's' }}</span>
    </p>
    <div class="lp-body">
      <nav class="lp-nav" aria-label="Sections">
        <button v-for="(s, i) in navSections" :key="s.id" type="button" class="lp-nav-item" :class="{ on: activeSec === s.id }" :aria-current="activeSec === s.id ? 'true' : undefined" @click="goSec(s.id)">
          <span class="lp-nav-n">{{ i + 1 }}</span>{{ s.label }}<span v-if="s.id === 'lp-rules' && ruleCount" class="lp-nav-count">{{ ruleCount }}</span><span v-if="secDirty[s.id]" class="lp-nav-unsaved" title="Changed, not saved yet">●</span>
        </button>
        <p class="lp-nav-note">Everything here saves with Save Changes below.</p>
      </nav>
      <div class="lp-content">
        <section id="lp-linked" :ref="el => setSec('lp-linked', el)" class="lp-sec" :class="{ 'lp-sec-unsaved': secDirty['lp-linked'] }">
          <header class="lp-sec-head">
            <div class="lp-sec-titles">
              <h3>Linked libraries<span v-if="secDirty['lp-linked']" class="lp-sec-chip">Not saved yet</span></h3>
              <p>The same library on each of your servers. Picking one adds it; Save Changes keeps it.</p>
            </div>
          </header>
          <div class="lp-panel">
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
                    :title="!memberAvailable(m) ? `This server (${m.serverId}) isn't configured or is disabled -- unlink it, or re-enable the server in Media Servers.` : undefined"
                  >
                    {{ serverDisplayLabel(m.serverId) }}: {{ memberLibraryName(m) }}
                    <span v-if="!memberAvailable(m)" class="chip-warning">⚠ not configured</span>
                    <button type="button" class="chip-remove" title="Unlink" @click="unlinkMember(m)">✕</button>
                  </span>
                </div>
                <span v-else class="server-row-empty">Not linked</span>
              </div>
            </div>

            <div class="add-linked-row">
              <select v-model="pickedKey" class="linked-add-select" @change="addPicked">
                <option value="">+ Link a library...</option>
                <optgroup v-for="srv in pickerGroups" :key="srv.serverId" :label="srv.label">
                  <option v-for="o in srv.options" :key="`${o.serverId}:${o.libraryId}`" :value="`${o.serverId}:${o.libraryId}`">
                    {{ o.libraryName }}
                  </option>
                </optgroup>
              </select>
            </div>
            <p v-if="siloSharedNote" class="link-hint silo-shared-hint">{{ siloSharedNote }}</p>
            <p v-if="!pickerGroups.length && !group.members.length" class="no-labels-hint">
              No media servers set up yet, or none reachable. Add one in Settings → Media Servers.
            </p>
          </div>
          <div v-if="hasMultipleMembers" class="lp-divider"></div>
          <div v-if="hasMultipleMembers" class="merge-toggle-section lp-merge">
            <label class="checkbox-label">
              <input type="checkbox" :checked="mergeEnabled" @change="onMergeToggle" />
              <span>Show a title found on more than one server as one card</span>
              <span v-if="mergeUnsaved" class="unsaved-dot" title="Not saved yet">● Unsaved</span>
            </label>
            <span class="help-text">On by default. Off shows each server's copy as its own card in the Movies and TV grids.</span>
          </div>
          </div>
        </section>
<template v-if="hasAnyMember">
        <section id="lp-art" :ref="el => setSec('lp-art', el)" class="lp-sec" :class="{ 'lp-sec-unsaved': secDirty['lp-art'] }">
          <header class="lp-sec-head">
            <div class="lp-sec-titles">
              <h3>Artwork<span v-if="secDirty['lp-art']" class="lp-sec-chip">Not saved yet</span></h3>
              <p>What each title gets. Rules and choices made by hand win over this.</p>
            </div>
            <div class="lp-head-btns">
              <button type="button" class="map-toggle" @click="showArtGuide = true">Walk me through it</button>
            </div>
          </header>
          <div class="lp-panel">
          <div class="auto-gen-section library-default">
            <ArtPlanEditor
              :model-value="plan"
              :is-tv="isTv"
              :poster-presets="allPresets"
              :thumb-presets="thumbPresets"
              :card-presets="cardPresets"
              :backdrop-presets="backdropPresets"
              :has-thumb="hasThumb"
              @update:model-value="onArtPlan"
            />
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
            <!-- v2.2.0 release 3: the library map, folded under Advanced. -->
            <details class="fold adv-fold" @toggle="showMap = ($event.target as HTMLDetailsElement).open">
              <summary>
                <span class="fold-name">Advanced: the library map</span>
                <span class="fold-what">Every rule and the library default as one table: what each piece gets, and from where</span>
              </summary>
              <div class="fold-body">
                <LibraryMap
                  v-if="showMap"
                  :group="group"
                  :plan="plan"
                  :rules="group.posterModeRules || []"
                  :is-tv="isTv"
                  :poster-presets="allPresets"
                  :thumb-presets="thumbPresets"
                  :card-presets="cardPresets"
                  :counts="ruleMatchCounts[group.id] || []"
                />
              </div>
            </details>
          </div>
          </div>
        </section>
        <section id="lp-rules" :ref="el => setSec('lp-rules', el)" class="lp-sec" :class="{ 'lp-sec-unsaved': secDirty['lp-rules'] }">
          <header class="lp-sec-head">
            <div class="lp-sec-titles">
              <h3>Rules<span v-if="secDirty['lp-rules']" class="lp-sec-chip">Not saved yet</span></h3>
              <p>{{ plexMember ? `A Plex label or a ${arrLabel} tag` : `A ${arrLabel} tag` }} gives a title a different plan.</p>
            </div>
          </header>
          <div class="lp-panel">
          <!-- v1.9.156: shown here, changed on the Radarr/Sonarr card (Settings → Media Servers). -->
          <div v-if="arrChoices.length" class="arr-link">
            <span class="label-text">{{ arrLabel }}</span>
            <div class="arr-link-line">
              <span class="arr-link-name">{{ arrLinked ? arrDisplayName(arrLinked) : `None: ticked on no ${arrLabel}` }}</span>
              <button type="button" class="link-btn" @click="editArr">{{ arrLinked ? 'Edit' : `Pick a ${arrLabel}` }}</button>
            </div>
            <span class="help-text">Each library uses one {{ arrLabel }}, ticked under Libraries on its card in Settings → Media Servers. It sends this library's webhook, and rules can use its tags. Simposter only reads tags.</span>
          </div>
          <PosterModeRules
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
            :library-defaults="libraryDefaults"
            @update:rules="onRulesChange"
          />
          <p v-if="!(plexMember || arrLinkedId) && !(group.posterModeRules || []).length" class="help-text">Link a Plex library, or add a {{ arrLabel }} in Settings → Media Servers, to add rules.</p>
          </div>
        </section>
        <section id="lp-server" :ref="el => setSec('lp-server', el)" class="lp-sec" :class="{ 'lp-sec-unsaved': secDirty['lp-server'] }">
          <header class="lp-sec-head">
            <div class="lp-sec-titles">
              <h3>Server changes<span v-if="secDirty['lp-server']" class="lp-sec-chip">Not saved yet</span></h3>
              <p>What happens when a poster changes on the server{{ plexMember ? ', and labels removed on send' : '' }}.</p>
            </div>
          </header>
          <div class="lp-panel">
          <div class="auto-send-section">
            <label class="auto-send-thumb on-change-field">
              <span class="label-text">If a poster changes on the server</span>
              <select :value="group.onServerChange || ''" @change="setGroupField('onServerChange', ($event.target as HTMLSelectElement).value || null)">
                <option value="">Use the History setting</option>
                <option value="list">Leave it, list it in History</option>
                <option value="notify">Leave it and tell me</option>
                <option value="resend">Put Simposter's poster back</option>
                <option value="off">Don't check</option>
              </select>
            </label>
            <span class="help-text">When a scan finds art changed by someone else, like Kometa or a manual edit. A title's own Poster plan wins.</span>
          </div>
          <div v-if="plexMember" class="labels-section">
            <div class="labels-head">
              <span class="label-text">Labels to remove when sending to Plex</span>
              <button type="button" class="link-btn" :disabled="labelsLoading" @click="emit('refresh-labels')">
                {{ labelsLoading ? 'Loading…' : 'Refresh labels' }}
              </button>
            </div>
            <div v-if="labelChoices.length" class="labels-grid">
              <label
                v-for="label in labelChoices"
                :key="label"
                class="label-checkbox"
                :class="{ locked: isKometaLocked(label) }"
                :title="isKometaLocked(label) ? 'Always removed while Kometa compatibility is on (Settings → Libraries)' : undefined"
              >
                <input
                  type="checkbox"
                  :checked="isKometaLocked(label) || removeLabels.includes(label)"
                  :disabled="isKometaLocked(label)"
                  @change="emit('toggle-label', label)"
                />
                <span>{{ label }}</span>
              </label>
            </div>
            <p v-else class="help-text">No labels found in this Plex library yet. Scan it, then click Refresh labels.</p>
          </div>
          <div v-if="status && hasAnyMember && groupSaved" class="group-status">
            <div class="group-status-row">
              <span class="group-status-name">Media Mirror</span>
              <span class="group-status-text">{{ mirrorSummary }}</span>
              <router-link :to="pageLink('media-mirror')" class="group-status-link">Open</router-link>
            </div>
            <div class="group-status-row">
              <span class="group-status-name">Overlay Refresh</span>
              <span class="group-status-text">{{ refreshSummary }}</span>
              <router-link :to="pageLink('overlay-refresh')" class="group-status-link">Open</router-link>
            </div>
          </div>
          </div>
        </section>
</template>
        <section id="lp-manage" :ref="el => setSec('lp-manage', el)" class="lp-sec lp-danger">
          <header class="lp-sec-head">
            <div class="lp-sec-titles">
              <h3>Scan and remove</h3>
              <p>Scan this library now, or remove the group from Simposter.</p>
            </div>
          </header>
          <div class="lp-panel">
          <div class="library-actions">
            <!-- One Scan button for every group, disabled while ANY scan is running
                 (one scan at a time, server-wide). A group with a main-Plex library
                 scans through the parent (Plex scan + its linked libraries); any
                 other group scans each of its libraries directly. -->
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
          <p v-if="scanError" class="scan-error">{{ scanError }}</p>
          </div>
        </section>
      </div>
    </div>
    </template>

    <template v-else>
    <div class="library-actions">
      <!-- One Scan button for every group, disabled while ANY scan is running
           (one scan at a time, server-wide). A group with a main-Plex library
           scans through the parent (Plex scan + its linked libraries); any
           other group scans each of its libraries directly. -->
      <button
        v-if="hasAnyMember"
        @click="plexMember ? emit('scan-plex') : scanNonPlex()"
        :disabled="scanCooldown || anyScanRunning"
        class="scan-btn"
        :title="anyScanRunning && !thisGroupScanning ? 'Another scan is running' : `Scan ${group.name || 'this group'}`"
      >
        {{ thisGroupScanning ? 'Scanning...' : 'Scan' }}
      </button>
      <button v-if="expanded" @click="removeGroup" class="remove-btn">Remove Group</button>
    </div>
    <p v-if="scanError" class="scan-error">{{ scanError }}</p>
    </template>
    <div v-if="expanded" ref="popFooter" class="lib-pop-footer">
      <span class="lib-pop-note" :class="{ 'lib-pop-note-warn': anyDirty || canSave }">{{ footerNote }}</span>
      <button type="button" class="edit-toggle" @click="requestClose">Done</button>
      <button type="button" class="primary lib-pop-save" :disabled="!(canSave || anyDirty)" @click="saveNow">
        {{ canSave || anyDirty ? 'Save Changes' : 'No Changes' }}
      </button>
    </div>
  </div>
  <!-- pr-116 edits: closing with changes not saved asks first. -->
  <div v-if="expanded && askClose" class="lib-ask-overlay" @mousedown.self="askClose = false">
    <div class="lib-ask" role="alertdialog" aria-modal="true" aria-labelledby="lib-ask-title">
      <h3 id="lib-ask-title">Save your changes to {{ group.name || 'this library' }}?</h3>
      <p>You changed {{ dirtyNames }}. They aren't saved yet.</p>
      <div class="lib-ask-btns">
        <button v-if="baselineGroup" type="button" class="btn-save" @click="discardAndClose">Discard changes</button>
        <button type="button" class="btn-save" @click="askClose = false">Keep editing</button>
        <button type="button" class="btn-plex" @click="saveNow(); closeNow()">Save changes</button>
      </div>
    </div>
  </div>
  </div>
  </Teleport>
</template>

<script setup lang="ts">
import { useBottomBar } from '@/composables/useBottomBar'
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
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { KOMETA_LABEL } from '@/services/labelsToRemove'
import { isSiloServer, siloGroupNames, siloSharedImageNote } from '@/services/siloGroups'
import { useSettingsStore, type LibraryGroup, type LibraryGroupMember, type PosterModeRule, type RulePosterMode, type ArtPlan } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import { arrDisplayName, libraryArrId } from '@/services/arrWebhook'
import PosterModeRules from './PosterModeRules.vue'
import ArtPlanEditor from './ArtPlanEditor.vue'
import LibraryArtGuide from './LibraryArtGuide.vue'
import LibraryMap from './LibraryMap.vue'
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
  // v1.9.108: the page has unsaved changes (the pop-out's Save button).
  canSave?: boolean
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
  // Media Mirror / Overlay Refresh status from /api/media-server/library-groups/status.
  status?: GroupStatus | null
  // Labels ticked for this group's Plex library, and the Kometa compatibility
  // setting (which always adds "Overlay").
  removeLabels?: string[]
  // v1.9.161: the same library's labels as last saved, so ticking or unticking
  // one marks the pop-out unsaved like any other field.
  savedRemoveLabels?: string[]
  kometaCompatibility?: boolean
  labelsLoading?: boolean
}>()

// Status line helpers (Media Mirror / Overlay Refresh).
const groupSaved = computed(() => !!props.initialGroup)

// Collapsed to a summary by default; a new group with nothing linked opens
// straight away, since there's nothing to summarize yet.
const expanded = ref(!props.group.members.length)
// v1.9.108: the pop-out locks the page behind it and closes with Escape.
function onPopKey(e: KeyboardEvent) {
  if (e.key !== 'Escape' || !expanded.value || (e.target as HTMLElement)?.closest?.('select')) return
  if (askClose.value) { askClose.value = false; return }
  requestClose()
}

// pr-116 edits: this group's own unsaved changes, section by section, so the
// pop-out shows what changed (the page's yellow outline sits behind it) and
// closing asks to save. Compared with the last saved copy of the group; a
// group the page has no saved copy of yet is compared with how it looked
// when the pop-out opened.
const openedAs = ref<LibraryGroup | null>(null)
watch(expanded, open => {
  if (open) openedAs.value = JSON.parse(JSON.stringify(props.group))
}, { immediate: true })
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
  'lp-rules': ['posterModeRules', 'arrInstanceId'],
  'lp-server': ['onServerChange'],
}
// v1.9.161: Labels to remove live in the page's settings, not in the group, so
// they're compared with the saved list on their own.
const labelsDirty = computed(() => {
  if (!plexMember.value || !props.savedRemoveLabels) return false
  const a = [...new Set(props.removeLabels || [])].sort()
  const b = [...new Set(props.savedRemoveLabels)].sort()
  return JSON.stringify(a) !== JSON.stringify(b)
})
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
const serverFieldsDirty = computed(() => !!groupSecDirty.value['lp-server'])
const secDirty = computed<Record<string, boolean>>(() =>
  labelsDirty.value ? { ...groupSecDirty.value, 'lp-server': true } : groupSecDirty.value)
const SECTION_NAMES: Record<string, string> = {
  'lp-linked': 'the linked libraries', 'lp-art': 'the artwork', 'lp-rules': 'the rules', 'lp-server': 'the server changes',
}
const anyDirty = computed(() => Object.values(secDirty.value).some(Boolean))
const dirtyNames = computed(() => {
  const names = Object.keys(SECTION_NAMES).filter(k => secDirty.value[k]).map(k =>
    // v1.9.161: only the labels changed in this section.
    k === 'lp-server' && labelsDirty.value && !serverFieldsDirty.value ? 'the labels to remove' : SECTION_NAMES[k])
  if (names.length <= 1) return names[0] || 'this library'
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
})
const footerNote = computed(() => anyDirty.value
  ? `You changed ${dirtyNames.value}. Save Changes keeps it.`
  : props.canSave ? 'Other settings on this page aren\'t saved yet.' : 'Everything is saved.')
const askClose = ref(false)
function closeNow() { askClose.value = false; expanded.value = false }
function requestClose() {
  if (anyDirty.value) { askClose.value = true; return }
  closeNow()
}
function saveNow() { emit('save') }
// Puts the group back as it was saved (or as it was when the pop-out opened).
function discardAndClose() {
  const base = baselineGroup.value
  if (base) {
    const copy = JSON.parse(JSON.stringify(base)) as LibraryGroup
    groups.value = groups.value.map(g => g.id === props.group.id ? copy : g)
    if (plexMember.value && (copy.name || '') !== (props.mapping?.displayName || '')) emit('update:mapping', { displayName: copy.name || '' })
  }
  if (labelsDirty.value) emit('reset-labels')
  closeNow()
}
watch(expanded, open => {
  document.body.style.overflow = open ? 'hidden' : ''
  if (open) window.addEventListener('keydown', onPopKey)
  else window.removeEventListener('keydown', onPopKey)
}, { immediate: true })
onBeforeUnmount(() => {
  if (expanded.value) document.body.style.overflow = ''
  window.removeEventListener('keydown', onPopKey)
})

// Label checklist: the library's own labels, plus "Overlay" (shown ticked and
// locked) while Kometa compatibility is on, even if no item has it yet.
const removeLabels = computed(() => props.removeLabels || [])
const isKometaLocked = (label: string) => !!props.kometaCompatibility && label === KOMETA_LABEL
const labelChoices = computed(() => {
  const set = new Set<string>(props.availableLabels || [])
  removeLabels.value.forEach(l => set.add(l))
  if (props.kometaCompatibility) set.add(KOMETA_LABEL)
  return [...set].sort((a, b) => a.localeCompare(b))
})

// Plex, then Jellyfin, Emby and Silo, as in the edit view.
const summaryMembers = computed(() => {
  const order = ['plex', 'jellyfin', 'emby', 'silo']
  const rank = (m: LibraryGroupMember) => { const i = order.indexOf(serverTypeFor(m.serverId)); return i === -1 ? 9 : i }
  return [...props.group.members].sort((x, y) => rank(x) - rank(y))
})

const summaryParts = computed<{ text: string; warn?: boolean }[]>(() => {
  const parts: { text: string; warn?: boolean }[] = []
  if (props.group.members.some(m => !memberAvailable(m))) {
    parts.push({ text: 'A linked server is missing or disabled', warn: true })
  }
  const preset = props.allPresets.find(p => p.id === presetValue.value)
  if (preset) parts.push({ text: `Design: ${preset.name}` })
  if (autoGenEnabled.value) {
    parts.push(preset
      ? { text: 'New titles: on' }
      : { text: 'New titles on, no design preset', warn: true })
  } else {
    parts.push({ text: 'New titles: off' })
    // v1.9.165: a webhook draws with the design preset too.
    if (needsWebhookPreset.value) parts.push({ text: `No design preset for its ${arrLabel.value} webhook`, warn: true })
  }
  const extras = [
    props.group.autoSendBackdrop ? 'backdrop' : '',
    props.group.autoSendThumbArt ? 'thumb art' : '',
  ].filter(Boolean)
  if (props.group.autoSendPoster === false) parts.push({ text: extras.length ? `Sends ${extras.join(' and ')}, no poster` : 'Sends no poster' })
  else if (extras.length) parts.push({ text: `Also sends ${extras.join(' and ')}` })
  if (hasMultipleMembers.value && !mergeEnabled.value) parts.push({ text: 'Not merged' })
  if (plexMember.value) {
    const n = new Set([...(props.removeLabels || []), ...(props.kometaCompatibility ? [KOMETA_LABEL] : [])]).size
    if (n) parts.push({ text: `Removes ${n} Plex label${n === 1 ? '' : 's'}` })
  }
  if (props.group.posterModeDefault) parts.push({ text: `Poster plan: ${MODE_LABELS[props.group.posterModeDefault]}` })
  const rules = (props.group.posterModeRules || []).length
  if (rules) parts.push({ text: `${rules} poster mode rule${rules === 1 ? '' : 's'}` })
  return parts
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
  'toggle-label': [label: string]
  // v1.9.161: Discard puts this library's labels back as saved.
  'reset-labels': []
  'refresh-labels': []
  // v1.9.108: the pop-out's Save button (the page-wide Save).
  'save': []
}>()

const settingsStore = useSettingsStore()
const groups = settingsStore.libraryGroups
// Silo shares one image per title across its libraries; say so when this
// group's Silo library isn't the only one in a group.
const siloSharedNote = computed(() => {
  const servers = settingsStore.mediaServers.value
  if (!props.group.members.some(m => isSiloServer(m.serverId, servers))) return ''
  const names = siloGroupNames(groups.value, servers)
  return names.length > 1 ? siloSharedImageNote(names) : ''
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
const popFooter = ref<HTMLElement | null>(null)
useBottomBar(popFooter)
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
    .map(d => ({ ...d, members: props.group.members.filter(m => serverTypeFor(m.serverId) === d.type) }))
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

const availablePlexLibraries = computed(() =>
  props.plexLibraries
    .filter(p => p.type === (props.mediaType === 'movie' ? 'movie' : 'show'))
    .filter(p => !props.usedPlexLibraryIds.has(p.key))
)

function linkPlex(key: string) {
  const opt = props.plexLibraries.find(p => p.key === key)
  if (!opt) return
  groups.value = groups.value.map(g =>
    g.id === props.group.id
      ? { ...g, members: [...g.members, { serverId: 'plex-1', libraryId: opt.key, libraryName: opt.title }] }
      : g
  )
  emit('link-plex', opt.key, opt.title)
}

const availableToAdd = computed(() => {
  const linkedKeys = new Set(props.group.members.map(m => `${m.serverId}:${m.libraryId}`))
  const usedElsewhere = new Set<string>()
  for (const g of groups.value) {
    if (g.id === props.group.id) continue
    for (const m of g.members) usedElsewhere.add(`${m.serverId}:${m.libraryId}`)
  }
  return props.discovered
    .filter(d => d.mediaType === props.mediaType && d.serverId !== 'plex-1')
    .filter(d => {
      const key = `${d.serverId}:${d.libraryId}`
      return !linkedKeys.has(key) && !usedElsewhere.has(key)
    })
})

// The shared picker: every server's unlinked libraries, grouped by server. A
// group holds at most one library from the main Plex server.
type PickerOption = { serverId: string; libraryId: string; libraryName: string }
const pickerGroups = computed(() => {
  const options: PickerOption[] = []
  if (plexConfigured.value && !plexMember.value) {
    for (const p of availablePlexLibraries.value) options.push({ serverId: 'plex-1', libraryId: p.key, libraryName: p.title })
  }
  for (const d of availableToAdd.value) options.push({ serverId: d.serverId, libraryId: d.libraryId, libraryName: d.libraryName })
  const byServer: { serverId: string; label: string; options: PickerOption[] }[] = []
  for (const o of options) {
    let g = byServer.find(b => b.serverId === o.serverId)
    if (!g) {
      g = { serverId: o.serverId, label: serverDisplayLabel(o.serverId), options: [] }
      byServer.push(g)
    }
    g.options.push(o)
  }
  return byServer
})

const pickedKey = ref('')
function addPicked() {
  if (!pickedKey.value) return
  const sep = pickedKey.value.indexOf(':')
  const serverId = pickedKey.value.slice(0, sep)
  const libraryId = pickedKey.value.slice(sep + 1)
  pickedKey.value = ''
  if (serverId === 'plex-1') {
    linkPlex(libraryId)
    return
  }
  const lib = props.discovered.find(d => d.serverId === serverId && d.libraryId === libraryId)
  if (!lib) return
  groups.value = groups.value.map(g =>
    g.id === props.group.id
      ? { ...g, members: [...g.members, { serverId: lib.serverId, libraryId: lib.libraryId, libraryName: lib.libraryName }] }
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
// v1.9.156: the link is changed on the Radarr/Sonarr card. Edit closes this
// pop-out (its changes stay staged for Save) and opens that card.
const router = useRouter()
function editArr() {
  const id = arrLinked.value?.id || arrChoices.value[0]?.id || ''
  closeNow()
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
const defaultArtPlan = (): ArtPlan => ({
  scan: false, fillFollowedGaps: false, oneCreator: false,
  poster: { auto: true, source: 'design', templateId: null, presetId: null, overlays: false, waiting: 'server' },
  season: { source: 'series', templateId: null, presetId: null, waiting: 'server', overlays: false },
  thumb: { auto: false, source: 'design', presetId: null, waiting: 'server', overlays: false },
  backdrop: { auto: false, source: 'tmdb', waiting: 'tmdb', overlays: false },
  titlecard: { auto: false, source: 'design', presetId: null, waiting: 'server', overlays: false },
})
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
const showMap = ref(false)  // v1.9.106: the library map
const showArtGuide = ref(false)  // pr-116 edits: the Artwork walkthrough

// v1.9.109: the pop-out is split into numbered sections with a side menu.
const popRef = ref<HTMLElement | null>(null)
const secEls: Record<string, HTMLElement> = {}
function setSec(id: string, el: unknown) { if (el instanceof HTMLElement) secEls[id] = el; else delete secEls[id] }
const ruleCount = computed(() => (props.group.posterModeRules || []).length)
const navSections = computed(() => [
  { id: 'lp-linked', label: 'Linked libraries' },
  ...(hasAnyMember.value ? [
    { id: 'lp-art', label: 'Artwork' },
    { id: 'lp-rules', label: 'Rules' },
    { id: 'lp-server', label: 'Server changes' },
  ] : []),
  { id: 'lp-manage', label: 'Scan and remove' },
])
const activeSec = ref('lp-linked')
let navLockUntil = 0
function goSec(id: string) {
  activeSec.value = id
  navLockUntil = Date.now() + 1000
  secEls[id]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function onPopScroll() {
  const box = popRef.value
  if (!box || !expanded.value || Date.now() < navLockUntil) return
  const top = box.getBoundingClientRect().top + 120
  let cur = navSections.value[0]?.id || 'lp-linked'
  for (const s of navSections.value) {
    const el = secEls[s.id]
    if (el && el.getBoundingClientRect().top <= top) cur = s.id
  }
  if (box.scrollTop + box.clientHeight >= box.scrollHeight - 4) cur = navSections.value[navSections.value.length - 1]?.id || cur
  activeSec.value = cur
}
watch(expanded, open => { if (open) activeSec.value = 'lp-linked' })
// v1.9.107: the Library default's design preset (the Poster box's Preset), by name.
const designPresetName = computed(() => {
  const po = props.group.artPlan?.poster
  if (!po?.presetId) return ''
  const id = `${po.templateId || 'uniformlogo'}:${po.presetId}`
  return props.allPresets.find(p => p.id === id)?.name || po.presetId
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
.adv-fold { margin-top: 12px; }
/* v1.9.108: the pop-out editor */
.lib-pop-off { display: contents; }
.lib-pop-overlay { position: fixed; inset: 0; z-index: 1200; display: flex; align-items: center; justify-content: center; padding: 3vh 16px; background: rgba(0, 0, 0, 0.6); backdrop-filter: blur(2px); }
.group-card.lib-pop { width: min(1100px, 100%); max-height: 94vh; overflow-y: auto; overscroll-behavior: contain; margin: 0 auto; padding: 0 20px; background: var(--surface, #16181d); border-color: rgba(61, 214, 183, 0.3); box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5); }
.group-card.lib-pop:hover { background: var(--surface, #16181d); }
.lib-pop > .group-heading-row { position: sticky; top: 0; z-index: 2; margin: 0 -20px 14px; padding: 14px 20px; background: inherit; border-bottom: 1px solid rgba(255, 255, 255, 0.06); border-radius: 8px 8px 0 0; }
.lib-pop-footer { position: sticky; bottom: 0; z-index: 2; display: flex; align-items: center; justify-content: flex-end; gap: 10px; margin: 14px -20px 0; padding: 12px 20px; background: inherit; border-top: 1px solid rgba(255, 255, 255, 0.06); border-radius: 0 0 8px 8px; }
.lib-pop-note { margin-right: auto; font-size: var(--fs-caption); color: var(--text-muted); }
.lib-pop-footer .edit-toggle { margin-left: 0; }
/* pr-116 edits: this group's unsaved changes. */
.group-card-unsaved:not(.lib-pop) { box-shadow: inset 3px 0 0 #fbbf24; }
.lib-pop-note-warn { color: #fbbf24; font-weight: 600; }
.lp-nav-unsaved { margin-left: auto; color: #fbbf24; font-size: 10px; line-height: 1; }
.lp-nav-count + .lp-nav-unsaved { margin-left: 6px; }
.lp-sec-unsaved > .lp-panel { box-shadow: inset 3px 0 0 #fbbf24; }
.lp-sec-chip { display: inline-block; margin-left: 10px; padding: 1px 8px; border-radius: 10px; vertical-align: middle; background: color-mix(in srgb, #fbbf24 16%, transparent); color: #fbbf24; font-size: var(--fs-caption); font-weight: 600; }
.lib-ask-overlay { position: fixed; inset: 0; z-index: 1250; display: flex; align-items: center; justify-content: center; padding: 20px; background: rgba(0, 0, 0, 0.5); }
.lib-ask { width: min(440px, 100%); padding: 20px 22px; border-radius: 14px; background: var(--surface); border: 1px solid var(--border); box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45); color: var(--text-primary); }
.lib-ask h3 { margin: 0 0 6px; font-size: var(--fs-lead); }
.lib-ask p { margin: 0 0 16px; font-size: var(--fs-small); color: var(--text-secondary); }
.lib-ask-btns { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
:root[data-theme='light'] .lib-pop-note-warn,
:root[data-theme='light'] .lp-nav-unsaved,
:root[data-theme='light'] .lp-sec-chip { color: color-mix(in srgb, #fbbf24 55%, black); }
.lib-pop-save { padding: 6px 16px; border: 1px solid var(--accent); border-radius: 6px; background: var(--accent); color: #04130f; font-size: var(--fs-small); font-weight: 600; cursor: pointer; }
.lib-pop-save:disabled { opacity: 0.45; cursor: not-allowed; }
.group-card-placeholder { border-style: dashed; }
.editing-chip { padding: 1px 8px; border-radius: 10px; background: rgba(61, 214, 183, 0.14); color: var(--accent); font-size: var(--fs-caption); }
@media (max-width: 600px) {
  .lib-pop-overlay { padding: 0; }
  .group-card.lib-pop { height: 100%; max-height: 100%; border-radius: 0; padding: 0 12px; }
  .lib-pop > .group-heading-row, .lib-pop-footer { margin-left: -12px; margin-right: -12px; padding-left: 12px; padding-right: 12px; border-radius: 0; }
}
:root[data-theme='light'] .group-card.lib-pop, :root[data-theme='light'] .group-card.lib-pop:hover { background: var(--surface, #fff); }

.group-card {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 8px;
  padding: 14px;
  margin-bottom: 12px;
  transition: background-color 0.2s, border-color 0.2s, color 0.2s, opacity 0.2s, transform 0.2s, box-shadow 0.2s;
}
.group-card:hover {
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(61, 214, 183, 0.3);
}
.group-card:last-of-type { margin-bottom: 0; }

.group-heading-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  min-height: 30px;
}
.group-heading { margin: 0; font-size: var(--fs-body); font-weight: 600; color: var(--text-primary); }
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
.edit-toggle {
  margin-left: auto;
  padding: 4px 12px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: var(--text-primary);
  font-size: var(--fs-small);
  cursor: pointer;
}
.edit-toggle:hover { border-color: var(--accent); color: var(--accent); }
.group-summary {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 12px;
}
.summary-servers {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.summary-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px 3px 4px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.06);
  font-size: var(--fs-body);
}
.summary-chip.chip-broken { border-color: rgba(255, 107, 107, 0.5); }
.summary-type {
  padding: 1px 6px;
  border-radius: 4px;
  font-size: var(--fs-caption);
  font-weight: 700;
  background: rgba(255, 255, 255, 0.08);
}
.summary-type.plex { color: #e5a00d; background: rgba(229, 160, 13, 0.14); }
.summary-type.jellyfin { color: #aa5cc3; background: rgba(170, 92, 195, 0.14); }
.summary-type.emby { color: #52b54b; background: rgba(82, 181, 75, 0.14); }
.summary-type.silo { color: #4f8fd6; background: rgba(79, 143, 214, 0.14); }
.summary-muted { color: var(--text-secondary); font-size: var(--fs-body); }
.summary-text {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  color: var(--text-secondary);
  font-size: var(--fs-small);
}
.summary-warn { color: #ffb86b; }
.labels-section {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}
.labels-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}
.link-btn {
  background: none;
  border: none;
  padding: 0;
  color: var(--accent);
  font-size: var(--fs-small);
  cursor: pointer;
}
.link-btn:disabled { opacity: 0.5; cursor: default; }
.labels-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 6px;
}
.label-checkbox {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.06);
  font-size: var(--fs-body);
  cursor: pointer;
  min-width: 0;
}
.label-checkbox span { overflow: hidden; text-overflow: ellipsis; }
.label-checkbox.locked { opacity: 0.75; cursor: default; }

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

.add-linked-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}
.linked-add-select {
  flex: 1;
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

.group-status {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 10px 0 4px;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.05);
  font-size: var(--fs-small);
}
.group-status-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}
.group-status-name {
  flex: 0 0 110px;
  color: var(--text-primary);
  font-weight: 600;
}
.group-status-text {
  flex: 1;
  min-width: 0;
  color: var(--text-secondary, #9aa4b2);
}
.group-status-link {
  color: var(--accent, #3dd6b7);
  text-decoration: none;
  font-weight: 600;
}
.group-status-link:hover { text-decoration: underline; }
</style>

<style scoped>
/* light theme: generated overrides (simposter-v2 UI polish) */
:root[data-theme='light'] .icon-btn:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .edit-toggle:hover { color: color-mix(in srgb, var(--accent) 75%, black); }
:root[data-theme='light'] .summary-type.plex { color: color-mix(in srgb, #e5a00d 55%, black); }
:root[data-theme='light'] .summary-type.jellyfin { color: var(--text-secondary); }
:root[data-theme='light'] .summary-type.emby { color: var(--text-secondary); }
:root[data-theme='light'] .summary-type.silo { color: color-mix(in srgb, #4f8fd6 55%, black); }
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
:root[data-theme='light'] .group-status-link { color: color-mix(in srgb, var(--accent) 75%, black); }
.ld-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.lp-head-btns { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.map-toggle { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border: 1px solid var(--border); border-radius: 6px; background: transparent; color: var(--text-secondary); font-size: var(--fs-meta); cursor: pointer; }
.map-toggle:hover, .map-toggle.on { color: var(--accent); border-color: rgba(61, 214, 183, 0.5); }

/* v1.9.109: the pop-out's numbered sections (same pieces as the Settings pages). */
.lp-sub { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: -6px 0 14px; font-size: var(--fs-small); color: var(--text-secondary); }
.lp-sub-rules { color: var(--accent); }
.lp-body { display: grid; grid-template-columns: 190px minmax(0, 1fr); gap: 24px; align-items: start; }
.lp-nav { position: sticky; top: 76px; display: flex; flex-direction: column; gap: 2px; }
.lp-nav-item { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border: 0; border-radius: 8px; background: none; color: var(--text-secondary); font-size: var(--fs-small); text-align: left; cursor: pointer; }
.lp-nav-item:hover { color: var(--text-primary); background: rgba(255, 255, 255, 0.04); }
.lp-nav-item.on { color: var(--text-primary); font-weight: 600; background: rgba(61, 214, 183, 0.12); box-shadow: inset 0 0 0 1px rgba(61, 214, 183, 0.35); }
.lp-nav-n { width: 22px; height: 22px; flex: none; display: grid; place-items: center; border-radius: 6px; background: rgba(148, 163, 184, 0.15); font-size: var(--fs-caption); font-weight: 700; }
.lp-nav-item.on .lp-nav-n { background: var(--accent); color: #0b0f17; }
.lp-nav-count { margin-left: auto; padding: 0 7px; border-radius: 9px; background: rgba(61, 214, 183, 0.15); color: var(--accent); font-size: var(--fs-caption); }
.lp-nav-note { margin: 12px 0 0; padding: 10px; border-radius: 8px; background: rgba(255, 255, 255, 0.03); font-size: var(--fs-caption); line-height: 1.45; color: var(--text-muted); }
.lp-content { display: flex; flex-direction: column; gap: 24px; min-width: 0; }
.lp-sec { scroll-margin-top: 76px; display: flex; flex-direction: column; gap: 10px; }
.lp-sec-head { display: flex; align-items: flex-end; gap: 12px; }
.lp-sec-titles { flex: 1; min-width: 0; }
.lp-sec-head h3 { margin: 0; font-size: var(--fs-lead); font-weight: 700; color: var(--text-primary); }
.lp-sec-head p { margin: 2px 0 0; font-size: var(--fs-small); color: var(--text-secondary); }
.lp-panel { padding: 14px 16px; border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 10px; background: rgba(255, 255, 255, 0.025); display: flex; flex-direction: column; gap: 14px; }
.lp-panel > * { margin-top: 0 !important; }
.lp-panel > .auto-send-section, .lp-panel > .arr-link, .lp-panel > .merge-toggle-section, .lp-panel > .auto-gen-section, .lp-panel > .library-actions, .lp-panel > .labels-section { padding-top: 0; border-top: 0; }
.lp-panel > * + .labels-section, .lp-panel > * + .group-status { padding-top: 14px; border-top: 1px solid rgba(255, 255, 255, 0.06); }
.lp-panel > .group-status { margin: 0; }
.lp-panel > .linked-card { border: 0; background: none; }
.lp-divider { height: 1px; background: rgba(255, 255, 255, 0.06); }
.lp-panel :deep(.mode-rules) { margin-top: 0; padding-top: 0; border-top: 0; }
.lp-panel :deep(.rules-title) { display: none; }
.lp-danger .lp-panel { border-color: rgba(255, 107, 107, 0.3); background: rgba(255, 107, 107, 0.05); }
.lp-danger .library-actions { flex-wrap: wrap; }
.lp-danger .remove-btn { margin-left: auto; }
@media (max-width: 800px) {
  .lp-body { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .lp-nav { position: static; flex-direction: row; overflow-x: auto; gap: 4px; }
  .lp-nav-item { white-space: nowrap; }
  .lp-nav-note { display: none; }
}
:root[data-theme='light'] .lp-panel { background: rgba(0, 0, 0, 0.02); border-color: rgba(0, 0, 0, 0.1); }
:root[data-theme='light'] .lp-nav-item.on .lp-nav-n { color: #fff; }
</style>
