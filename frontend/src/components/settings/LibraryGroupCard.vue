<template>
  <div class="group-card">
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
      <button type="button" class="edit-toggle" :aria-expanded="expanded" @click="expanded = !expanded">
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

    <!-- One row per server type (Plex, Jellyfin, Emby), all identical: a chip
         per linked library ("Server name: Library") with an ✕ to unlink, or
         "Not linked". One shared picker below adds a library from any server. -->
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
      <p class="link-hint">Picking a library adds it to this group. Click Save Changes to keep it.</p>
      <p v-if="siloSharedNote" class="link-hint silo-shared-hint">{{ siloSharedNote }}</p>
      <p v-if="!pickerGroups.length && !group.members.length" class="no-labels-hint">
        No media servers configured yet, or none reachable — add one in Settings → Media Servers.
      </p>
    </div>

    <!-- Merge-items toggle -- only meaningful once this group actually links
         more than one server, since with a single member there's nothing to
         ever collapse. True (default) is the original, always-existing
         behavior (_dedupe_by_tmdb_id() -- one card per matched tmdb_id,
         governed by the preferred-server picker on the Movies/TV grid
         toolbar itself, Quirk #85). False shows every linked server's own
         copy of a title as its own separate card. -->
    <div v-if="hasMultipleMembers" class="merge-toggle-section">
      <label class="checkbox-label">
        <input type="checkbox" :checked="mergeEnabled" @change="onMergeToggle" />
        <span>Merge items found on more than one linked server into a single poster</span>
        <span v-if="mergeUnsaved" class="unsaved-dot" title="Not saved yet">● Unsaved</span>
      </label>
      <span class="help-text">
        On (default): the same movie/show on Plex and Jellyfin shows as one card, using whichever server the grid's "Show posters from" preference picks.
        Off: each linked server's own copy shows as its own separate card.
        Takes effect on the Movies/TV grid after you click Save Changes.
      </span>
    </div>

    <!-- Auto-generate settings -- when a Plex member exists, this reads/writes
         that Plex library's own mapping entry (still the source of truth
         auto_generate.py/webhooks.py/scheduler.py actually consume); when
         there's no Plex member, it reads/writes the LibraryGroup's own
         fields directly (the only storage a Plex-less group has). -->
    <!-- Library default (v1.9.89): the poster plan, the design preset (used by
         scans, webhooks and MediUX fallbacks, backend/design_preset.py) and
         whether a scan makes posters for new titles. -->
    <div v-if="hasAnyMember" class="auto-gen-section library-default">
      <span class="label-text">Library default</span>
      <div class="default-grid">
        <label>
          <span class="help-text">Poster plan</span>
          <select :value="group.posterModeDefault || ''" aria-label="Poster plan for every title"
                  @change="onDefaultModeChange((($event.target as HTMLSelectElement).value || null) as PosterModeRule['mode'] | null)">
            <option value="">Simposter design</option>
            <option value="mediux">MediUX (auto pick)</option>
            <option value="mediux_overlay">MediUX (auto pick) + overlays</option>
            <option value="leave_alone">Keep server poster</option>
            <option value="overlay_only">Server poster + overlays</option>
          </select>
        </label>
        <!-- The second box follows the plan (v1.9.90). -->
        <label v-if="plan === ''">
          <span class="help-text">Design preset</span>
          <select :value="presetValue" aria-label="Design preset" @change="onPresetChange(($event.target as HTMLSelectElement).value)">
            <option value="">None</option>
            <option v-for="preset in allPresets" :key="preset.id" :value="preset.id">{{ preset.name }}</option>
          </select>
        </label>
        <label v-if="plan === 'mediux_overlay' || plan === 'overlay_only'">
          <span class="help-text">{{ plan === 'overlay_only' ? 'Overlays for server posters' : 'Overlays for MediUX posters' }}</span>
          <select :value="overlayValue" aria-label="Overlay preset" @change="onOverlayChange(($event.target as HTMLSelectElement).value)">
            <option value="">{{ autoGenEnabled && presetValue ? 'Same as the design preset' : 'None' }}</option>
            <option v-for="preset in allPresets" :key="preset.id" :value="preset.id">{{ preset.name }}</option>
          </select>
        </label>
      </div>
      <span v-if="plan === ''" class="help-text">
        Webhooks and scans draw this library's posters with the design preset. A rule below can pick another preset.
        <template v-if="!presetValue"> With None, webhooks use the preset in their address, if any.</template>
      </span>
      <span v-else-if="plan === 'leave_alone'" class="help-text">Simposter doesn't change posters in this library. Titles a rule or you set to something else still get it.</span>
      <span v-else-if="plan === 'overlay_only'" class="help-text">The server's own poster stays, with these overlays drawn on it. A title keeps the preset last drawn on it.</span>
      <span v-else class="help-text">
        Each poster, season poster and title card comes from your best-ranked MediUX creator (Settings, Sources).
        What happens when none of them has a piece is set under If no creator has it yet, below.
      </span>
      <label v-if="plan !== ''" class="design-row">
        <span class="help-text">Titles set to Simposter design (by hand or a rule) use</span>
        <select :value="presetValue" aria-label="Design preset" @change="onPresetChange(($event.target as HTMLSelectElement).value)">
          <option value="">None</option>
          <option v-for="preset in allPresets" :key="preset.id" :value="preset.id">{{ preset.name }}</option>
        </select>
      </label>
      <span class="help-text">Rules below and plans set by hand in the editor or Batch Edit win over the poster plan. Saving a new plan applies it to every title, so with MediUX their posters are sent.</span>
      <!-- Followed sets (v1.9.91, backend/set_fallbacks.py) -->
      <template v-if="isTv">
        <label class="checkbox-label">
          <input type="checkbox" :checked="!!group.followFallbacks" @change="setGroup({ followFallbacks: ($event.target as HTMLInputElement).checked })" />
          <span>Fill gaps in followed sets</span>
        </label>
        <span class="help-text">
          When a show follows a MediUX set (Import + follow) and a new season or episode arrives that the set doesn't have yet,
          Simposter makes the season poster with the design preset{{ presetName ? ` (${presetName})` : '' }} and the title card with the preset below.
          When the creator adds theirs, it replaces yours.
        </span>
        <label v-if="group.followFallbacks" class="design-row">
          <span class="help-text">Title cards with</span>
          <select :value="group.cardFallbackPresetId || ''" aria-label="Title card preset for gaps" @change="setGroup({ cardFallbackPresetId: ($event.target as HTMLSelectElement).value || null })">
            <option value="">None (keep the server image)</option>
            <option v-for="p in cardPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          </select>
        </label>
        <span v-if="group.followFallbacks && !presetValue" class="help-text warn-text">No design preset is set, so new seasons keep the server's poster.</span>
      </template>
      <label class="checkbox-label">
        <input type="checkbox" :checked="autoGenEnabled" @change="onAutoGenToggle" />
        <span>Make posters for new titles a scan finds</span>
      </label>
      <span v-if="autoGenEnabled && !presetValue && (plan === '' || plan === 'leave_alone')" class="help-text warn-text">Pick a design preset, or scans can't make posters.</span>
    </div>

    <!-- What webhooks and auto-generate send for a new title (v1.9.80, backend/auto_extras.py).
         Stored on the group itself whether or not it has a Plex member. -->
    <!-- MediUX plans: what's made when no ranked creator has a piece (v1.9.92). -->
    <div v-if="hasAnyMember && isMediux" class="auto-send-section">
      <span class="label-text">If no creator has it yet</span>
      <span class="help-text">MediUX picks each piece from your ranked creators. When none of them has it:</span>
      <label class="auto-send-thumb on-change-field">
        <span class="help-text">Poster and season posters</span>
        <select :value="fallbackValue" aria-label="If no MediUX creator has the poster" @change="onFallbackChange(($event.target as HTMLSelectElement).value)">
          <option value="none">Keep the server poster</option>
          <option v-for="preset in allPresets" :key="preset.id" :value="preset.id">Make it with {{ preset.name }}</option>
        </select>
      </label>
      <label v-if="isTv" class="auto-send-thumb on-change-field">
        <span class="help-text">Title cards</span>
        <select :value="group.cardFallbackPresetId || ''" aria-label="Title cards no creator has" @change="setGroup({ cardFallbackPresetId: ($event.target as HTMLSelectElement).value || null })">
          <option value="">Keep the server image</option>
          <option v-for="p in cardPresets" :key="p.id" :value="p.id">Make them with {{ p.name || p.id }}</option>
        </select>
      </label>
      <span class="help-text">What Simposter makes is replaced when a ranked creator posts theirs.</span>
      <span class="help-text">MediUX doesn't send these, so Simposter can, once per new title:</span>
      <label class="checkbox-label">
        <input type="checkbox" :checked="!!group.mediuxSendBackdrop" @change="setGroup({ mediuxSendBackdrop: ($event.target as HTMLInputElement).checked })" />
        <span>Backdrop (the first textless backdrop)</span>
      </label>
      <label class="checkbox-label">
        <input type="checkbox" :checked="!!group.mediuxSendThumbArt" @change="setGroup({ mediuxSendThumbArt: ($event.target as HTMLInputElement).checked })" />
        <span>Thumb art (Jellyfin and Emby only)</span>
      </label>
      <label v-if="group.mediuxSendThumbArt" class="auto-send-thumb">
        <span class="label-text">Thumb art preset</span>
        <select :value="group.autoThumbPresetId || ''" @change="setGroupField('autoThumbPresetId', ($event.target as HTMLSelectElement).value || null)">
          <option value="">The poster preset, fitted to 16:9</option>
          <option v-for="p in thumbPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </label>
    </div>

    <!-- What webhooks and auto-generate send for a new title (v1.9.80, backend/auto_extras.py).
         Stored on the group itself whether or not it has a Plex member. -->
    <div v-if="hasAnyMember && !isMediux" class="auto-send-section">
      <span class="label-text">Automatic sends</span>
      <span class="help-text">What a webhook or a scan sends when a new title arrives in this library{{ plan ? ' (for titles set to Simposter design or Server poster + overlays)' : '' }}.</span>
      <label class="checkbox-label">
        <input type="checkbox" :checked="group.autoSendPoster !== false" @change="setGroupField('autoSendPoster', ($event.target as HTMLInputElement).checked)" />
        <span>Poster</span>
      </label>
      <label class="checkbox-label">
        <input type="checkbox" :checked="!!group.autoSendBackdrop" @change="setGroupField('autoSendBackdrop', ($event.target as HTMLInputElement).checked)" />
        <span>Backdrop (the first textless backdrop)</span>
      </label>
      <label class="checkbox-label">
        <input type="checkbox" :checked="!!group.autoSendThumbArt" @change="setGroupField('autoSendThumbArt', ($event.target as HTMLInputElement).checked)" />
        <span>Thumb art (Jellyfin and Emby only)</span>
      </label>
      <label v-if="group.autoSendThumbArt" class="auto-send-thumb">
        <span class="label-text">Thumb art preset</span>
        <select :value="group.autoThumbPresetId || ''" @change="setGroupField('autoThumbPresetId', ($event.target as HTMLSelectElement).value || null)">
          <option value="">The poster preset, fitted to 16:9</option>
          <option v-for="p in thumbPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
        </select>
      </label>
      <template v-if="isTv">
        <label class="checkbox-label">
          <input type="checkbox" :checked="!!group.autoSendTitleCards" @change="setGroup({ autoSendTitleCards: ($event.target as HTMLInputElement).checked })" />
          <span>Title cards</span>
        </label>
        <label v-if="group.autoSendTitleCards" class="auto-send-thumb">
          <span class="label-text">Title card preset</span>
          <select :value="group.cardFallbackPresetId || ''" @change="setGroup({ cardFallbackPresetId: ($event.target as HTMLSelectElement).value || null })">
            <option value="">Pick a title card preset</option>
            <option v-for="p in cardPresets" :key="p.id" :value="p.id">{{ p.name || p.id }}</option>
          </select>
        </label>
        <span v-if="group.autoSendTitleCards && !group.cardFallbackPresetId" class="help-text warn-text">Pick a title card preset, or no cards are made.</span>
      </template>
      <span class="help-text">
        Each title gets its backdrop and thumb art once. A new show gets title cards for all its episodes, and later episodes of a show Simposter made cards for get one too. Titles set to Keep server poster get none of these.
        <template v-if="group.autoSendPoster === false"> With Poster off, new titles keep the poster they come with.</template>
      </span>
    </div>

    <!-- If a poster, logo or backdrop changes on the server (v1.9.83, poster_drift.action_for). -->
    <div v-if="hasAnyMember" class="auto-send-section">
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
      <span class="help-text">When a scan finds a poster, logo or backdrop changed by someone else (Kometa, a manual edit, another tool). A title's own choice in its Poster plan wins.</span>
    </div>

    <!-- The Radarr (movies) / Sonarr (TV) whose tags this group's rules can read. -->
    <div v-if="hasAnyMember && (arrChoices.length || group.arrInstanceId)" class="arr-link">
      <label>
        <span class="label-text">{{ arrLabel }} for this group</span>
        <select :value="group.arrInstanceId || ''" @change="onArrChange(($event.target as HTMLSelectElement).value)">
          <option value="">None</option>
          <option v-for="inst in arrChoices" :key="inst.id" :value="inst.id">{{ inst.name || inst.url }}{{ inst.enabled === false ? ' (disabled)' : '' }}</option>
        </select>
        <span class="help-text">Lets a poster mode rule use a {{ arrLabel }} tag (for example one Aura adds). Simposter only reads tags.</span>
      </label>
    </div>

    <!-- Poster mode rules: a Plex label or a Radarr/Sonarr tag gives a title
         Overlay only / Leave alone. Shown when the group has a source for one. -->
    <PosterModeRules
      :group-id="group.id"
      :rules="group.posterModeRules || []"
      :available-labels="availableLabels"
      :has-plex="!!plexMember"
      :arr-label="arrLabel"
      :arr-instance-id="arrLinkedId"
      :can-rule="!!(plexMember || group.arrInstanceId)"
      :presets="allPresets"
      @update:rules="onRulesChange"
    />

    <!-- Plex labels removed when a poster is sent to this group's Plex library
         (moved here from the Libraries page). "Overlay" is always removed while
         Kometa compatibility is on. -->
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

    <!-- Settings for this group that live on its own pages (Media Mirror,
         Overlay Refresh), shown here so they aren't missed. Read-only. -->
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

    </template>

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
  </div>
</template>

<script setup lang="ts">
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
import { computed, nextTick, ref, watch } from 'vue'
import { KOMETA_LABEL } from '@/services/labelsToRemove'
import { isSiloServer, siloGroupNames, siloSharedImageNote } from '@/services/siloGroups'
import { useSettingsStore, type LibraryGroup, type LibraryGroupMember, type PosterModeRule } from '@/stores/settings'
import { mediaServerLabel } from '@/services/mediaServerLabel'
import PosterModeRules from './PosterModeRules.vue'
import { loadThumbPresets, loadCardPresets } from '@/services/thumbPresets'
import { MODE_LABELS } from '@/services/posterModes'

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
  // Media Mirror / Overlay Refresh status from /api/media-server/library-groups/status.
  status?: GroupStatus | null
  // Labels ticked for this group's Plex library, and the Kometa compatibility
  // setting (which always adds "Overlay").
  removeLabels?: string[]
  kometaCompatibility?: boolean
  labelsLoading?: boolean
}>()

// Status line helpers (Media Mirror / Overlay Refresh).
const groupSaved = computed(() => !!props.initialGroup)

// Collapsed to a summary by default; a new group with nothing linked opens
// straight away, since there's nothing to summarize yet.
const expanded = ref(!props.group.members.length)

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
  'refresh-labels': []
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
const arrChoices = computed(() =>
  // Enabled ones, plus the linked one even when it is disabled (so the select still shows it).
  settingsStore.arrInstances.value.filter(
    i => i.type === arrType.value && (i.enabled !== false || i.id === props.group.arrInstanceId),
  ),
)
// The linked instance, only while it still exists in the list.
const arrLinkedId = computed(() => {
  const id = props.group.arrInstanceId
  return id && settingsStore.arrInstances.value.some(i => i.id === id && i.type === arrType.value) ? id : null
})
function onArrChange(value: string) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, arrInstanceId: value || null } : g)
}
// Poster mode rules are staged like the other group fields; the page-wide Save sends them.
function onRulesChange(rules: PosterModeRule[]) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, posterModeRules: rules } : g)
}
function setGroupField(key: 'autoSendPoster' | 'autoSendBackdrop' | 'autoSendThumbArt' | 'autoThumbPresetId' | 'onServerChange', value: boolean | string | null) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, [key]: value } : g)
}
// Thumb art presets for the Automatic sends picker, fetched once per page load for every card.
const thumbPresets = ref<{ id: string; name?: string }[]>([])
loadThumbPresets().then(list => { thumbPresets.value = list })
const cardPresets = ref<{ id: string; name?: string }[]>([])
loadCardPresets().then(list => { cardPresets.value = list })

function onDefaultModeChange(mode: PosterModeRule['mode'] | null) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, posterModeDefault: mode } : g)
}
const mergeUnsaved = computed(() => {
  if (!props.initialGroup) return false
  return mergeEnabled.value !== (props.initialGroup.mergeItems !== false)
})
const autoGenEnabled = computed(() =>
  plexMember.value ? !!props.mapping?.autoGenerateEnabled : !!props.group.autoGenerateEnabled
)
function onAutoGenToggle(e: Event) {
  const checked = (e.target as HTMLInputElement).checked
  if (plexMember.value) {
    emit('update:mapping', { autoGenerateEnabled: checked })
  } else {
    groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, autoGenerateEnabled: checked } : g)
  }
}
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
const plan = computed(() => props.group.posterModeDefault || '')
const isTv = computed(() => props.group.mediaType === 'tv')
const isMediux = computed(() => plan.value === 'mediux' || plan.value === 'mediux_overlay')
const presetName = computed(() => props.allPresets.find(p => p.id === presetValue.value)?.name || '')
function splitPreset(value: string): [string | null, string | null] {
  if (!value) return [null, null]
  if (value.includes(':')) {
    const [t, p] = value.split(':')
    return [t ?? null, p ?? null]
  }
  return ['uniformlogo', value]
}
function setGroup(patch: Partial<LibraryGroup>) {
  groups.value = groups.value.map(g => g.id === props.group.id ? { ...g, ...patch } : g)
}
// Overlays for MediUX / server posters: LibraryGroup.mediuxOverlay* (v1.9.47).
const overlayValue = computed(() => {
  const p = props.group.mediuxOverlayPresetId
  return p ? `${props.group.mediuxOverlayTemplateId || 'uniformlogo'}:${p}` : ''
})
function onOverlayChange(value: string) {
  const [t, p] = splitPreset(value)
  setGroup({ mediuxOverlayTemplateId: t, mediuxOverlayPresetId: p })
}
// MediUX fallback (v1.9.90). Unset keeps the older rule: the design preset
// when "make posters for new titles" is on, else the server poster.
const fallbackValue = computed(() => {
  const p = props.group.mediuxFallbackPresetId
  if (p === 'none') return 'none'
  if (p) return `${props.group.mediuxFallbackTemplateId || 'uniformlogo'}:${p}`
  return autoGenEnabled.value && presetValue.value ? presetValue.value : 'none'
})
function onFallbackChange(value: string) {
  if (value === 'none') { setGroup({ mediuxFallbackTemplateId: null, mediuxFallbackPresetId: 'none' }); return }
  const [t, p] = splitPreset(value)
  setGroup({ mediuxFallbackTemplateId: t, mediuxFallbackPresetId: p })
}
function onPresetChange(value: string) {
  let templateId: string | null = null
  let presetId: string | null = value || null
  if (value.includes(':')) {
    const [t, p] = value.split(':')
    templateId = t ?? null
    presetId = p ?? null
  }
  if (plexMember.value) {
    emit('update:mapping', { autoGenerateTemplateId: templateId, autoGeneratePresetId: presetId })
  } else {
    groups.value = groups.value.map(g =>
      g.id === props.group.id ? { ...g, autoGenerateTemplateId: templateId, autoGeneratePresetId: presetId } : g
    )
  }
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

function removeGroup() {
  if (plexMember.value) {
    emit('remove-group')
    return
  }
  if (!window.confirm('Remove this group from Simposter? Its cache/settings are dropped, but nothing is deleted from the media server itself.')) return
  groups.value = groups.value.filter(g => g.id !== props.group.id)
}
</script>

<style scoped>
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

.arr-link label {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.arr-link select {
  padding: 8px 10px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.04);
  color: inherit;
  font-size: var(--fs-small);
  max-width: 360px;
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
</style>
